import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';

import '../../../core/contract/card_json.dart';
import '../../../core/domain/appointment_card.dart';
import '../../../core/domain/handoff_card.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_failure.dart';
import '../../../core/network/backoff.dart';
import '../../../core/network/sse_event.dart';
import '../domain/staff_repository.dart';

/// State of the live connection of the staff panel.
enum StaffFeedStatus {
  /// First connection in progress: nothing loaded yet.
  connecting,

  /// Lists loaded and `/events` open: changes show up as they happen.
  live,

  /// The connection dropped; the last lists stay on screen while the
  /// repository reconnects (with backoff) and reloads them.
  reconnecting,
}

/// [StaffRepository] over `GET /handoffs`, `GET /appointments` and the
/// `GET /events` stream, `docs/api-contract.md` §6 to §8.
///
/// One `/events` connection serves every watcher. It opens with the first
/// listener and closes with the last one. Each connection first opens
/// `/events`, then loads both lists, then applies the events that arrived in
/// between: the server does not replay history, so this order loses nothing,
/// and a card seen twice is merged by its id.
///
/// When the connection drops, the server ends the stream, an event is
/// malformed or the stream stays silent past [ApiClient.idleTimeout] (the
/// server sends a heartbeat every 15 s), the repository reconnects by itself
/// after a [Backoff] delay and reloads both lists. The watchers keep the last
/// lists meanwhile; [watchStatus] tells the panel what is going on.
final class HttpStaffRepository implements StaffRepository {
  /// Creates a repository talking to the API through [api].
  HttpStaffRepository(this._api, {Backoff? backoff})
    : _backoff = backoff ?? Backoff();

  /// Events kept while the lists load; more than this means something is
  /// wrong, and the connection starts over.
  static const maxEarlyEvents = 500;

  final ApiClient _api;
  final Backoff _backoff;
  final _handoffs = _Live<List<HandoffCard>>();
  final _appointments = _Live<List<AppointmentCard>>();
  final _status = _Live<StaffFeedStatus>();
  var _watchers = 0;
  _FeedRun? _run;
  var _disposed = false;

  @override
  Stream<List<HandoffCard>> watchHandoffs() => _watch(_handoffs);

  @override
  Stream<List<AppointmentCard>> watchAppointments() => _watch(_appointments);

  /// Emits the current connection state and every change. Listening also
  /// keeps the connection open.
  Stream<StaffFeedStatus> watchStatus() => _watch(_status);

  /// Closes the connection and ends every watcher stream. The repository
  /// must not be used afterwards.
  void dispose() {
    _disposed = true;
    _run?.stop();
    _run = null;
    for (final live in [_handoffs, _appointments, _status]) {
      live.closeAll();
    }
  }

  Stream<T> _watch<T extends Object>(_Live<T> live) {
    late final StreamController<T> controller;
    controller = StreamController<T>(
      onListen: () {
        if (_disposed) {
          unawaited(controller.close());
          return;
        }
        live.listeners.add(controller);
        if (live.value case final value?) {
          controller.add(value);
        }
        _retain();
      },
      onCancel: () {
        if (live.listeners.remove(controller)) {
          _release();
        }
      },
    );
    return controller.stream;
  }

  void _retain() {
    _watchers++;
    if (_watchers == 1) {
      final run = _FeedRun();
      _run = run;
      unawaited(_loop(run));
    }
  }

  void _release() {
    _watchers--;
    if (_watchers == 0) {
      _run?.stop();
      _run = null;
    }
  }

  Future<void> _loop(_FeedRun run) async {
    _backoff.reset();
    _status.set(
      _handoffs.value == null
          ? StaffFeedStatus.connecting
          : StaffFeedStatus.reconnecting,
    );
    while (!run.stopped) {
      try {
        await _connect(run);
      } on ApiFailure {
        // Any failure ends this connection; the loop reconnects below.
      }
      if (run.stopped) {
        return;
      }
      _status.set(StaffFeedStatus.reconnecting);
      await run.sleep(_backoff.next());
    }
  }

  /// One connection: open `/events`, load the lists, then stay live until
  /// the stream ends. Throws the [ApiFailure] that ended it, if any.
  Future<void> _connect(_FeedRun run) async {
    final connection = await _api.openEventStream(
      'GET',
      '/events',
      cancel: run.stopSignal,
    );
    final ended = Completer<ApiFailure?>();
    // Completes when the stream ends: a list still loading is then aborted,
    // so a drop during the load reconnects at once.
    final streamGone = Completer<void>();
    final early = <SseEvent>[];
    var loaded = false;

    void end([ApiFailure? failure]) {
      if (!ended.isCompleted) {
        ended.complete(failure);
      }
      if (!streamGone.isCompleted) {
        streamGone.complete();
      }
    }

    final subscription = connection.events.listen(
      (event) {
        if (run.stopped || ended.isCompleted) {
          return;
        }
        if (!loaded) {
          if (early.length < maxEarlyEvents) {
            early.add(event);
          } else {
            // Far more than a demo produces: start over from the lists.
            end(const ApiProtocolFailure());
          }
        } else if (!_apply([event])) {
          end(const ApiProtocolFailure());
        }
      },
      onError: (Object error) => end(
        error is ApiFailure ? error : const ApiNetworkFailure.connectionLost(),
      ),
      onDone: end,
    );
    final loadCancel = Future.any([run.stopSignal, streamGone.future]);
    try {
      final List<HandoffCard> handoffs;
      final List<AppointmentCard> appointments;
      try {
        handoffs = await _api.getJson(
          '/handoffs',
          CardJson.handoffList,
          cancel: loadCancel,
        );
        appointments = await _api.getJson(
          '/appointments',
          CardJson.appointmentList,
          cancel: loadCancel,
        );
      } on ApiCancelledFailure {
        if (run.stopped) {
          return;
        }
        // The stream ended while the lists loaded: report why it ended.
        final failure = await ended.future;
        if (failure != null) {
          throw failure;
        }
        return;
      }
      if (run.stopped) {
        return;
      }
      if (ended.isCompleted) {
        // Ended right as the lists arrived: reconnect without going live.
        final failure = await ended.future;
        if (failure != null) {
          throw failure;
        }
        return;
      }
      _working = (
        handoffs: _sortedHandoffs(handoffs),
        appointments: _sortedAppointments(appointments),
      );
      loaded = true;
      if (!_apply(early)) {
        throw const ApiProtocolFailure();
      }
      early.clear();
      _status.set(StaffFeedStatus.live);
      _backoff.reset();
      final failure = await ended.future;
      if (failure != null) {
        throw failure;
      }
    } finally {
      unawaited(subscription.cancel());
      connection.close();
    }
  }

  /// The lists being built by the current connection.
  ({List<HandoffCard> handoffs, List<AppointmentCard> appointments}) _working =
      (handoffs: const [], appointments: const []);

  /// Merges [events] into the lists and publishes them. Returns `false` when
  /// an event of the contract has a malformed payload (unknown event names
  /// are ignored).
  bool _apply(List<SseEvent> events) {
    var (:handoffs, :appointments) = _working;
    var valid = true;
    for (final event in events) {
      try {
        switch (event.event) {
          case 'appointment':
            final card = CardJson.appointment(_card(event.data));
            appointments = _sortedAppointments([
              for (final a in appointments)
                if (a.confirmationId != card.confirmationId) a,
              card,
            ]);
          case 'handoff':
            final card = CardJson.handoff(_card(event.data));
            handoffs = _sortedHandoffs([
              for (final h in handoffs)
                if (h.handoffId != card.handoffId) h,
              card,
            ]);
        }
      } on FormatException {
        valid = false;
      }
    }
    _working = (handoffs: handoffs, appointments: appointments);
    _handoffs.set(handoffs, equals: listEquals);
    _appointments.set(appointments, equals: listEquals);
    return valid;
  }

  static Object? _card(String data) => switch (jsonDecode(data)) {
    {'card': final Object? card} => card,
    final other => throw FormatException('Event without a card: $other'),
  };

  /// Soonest first (contract §6), ties by confirmation id.
  static List<AppointmentCard> _sortedAppointments(
    List<AppointmentCard> cards,
  ) {
    final sorted = [...cards]
      ..sort(
        (a, b) => switch (a.startAt.compareTo(b.startAt)) {
          0 => a.confirmationId.compareTo(b.confirmationId),
          final order => order,
        },
      );
    return List.unmodifiable(sorted);
  }

  /// Newest first (contract §7), ties by handoff id.
  static List<HandoffCard> _sortedHandoffs(List<HandoffCard> cards) {
    final sorted = [...cards]
      ..sort(
        (a, b) => switch (b.createdAt.compareTo(a.createdAt)) {
          0 => b.handoffId.compareTo(a.handoffId),
          final order => order,
        },
      );
    return List.unmodifiable(sorted);
  }
}

/// A value shared by several watcher streams: each new watcher gets the
/// current value first, then every change.
final class _Live<T extends Object> {
  final listeners = <StreamController<T>>[];
  T? value;

  void set(T next, {bool Function(T, T)? equals}) {
    final current = value;
    if (current != null &&
        (equals == null ? current == next : equals(current, next))) {
      return;
    }
    value = next;
    for (final listener in listeners.toList()) {
      listener.add(next);
    }
  }

  void closeAll() {
    for (final listener in listeners.toList()) {
      unawaited(listener.close());
    }
    listeners.clear();
  }
}

/// The life of the feed between the first watcher and the last one.
final class _FeedRun {
  final _stop = Completer<void>();

  /// Completes when the feed stops (no watcher left, or disposed).
  Future<void> get stopSignal => _stop.future;

  bool get stopped => _stop.isCompleted;

  void stop() {
    if (!_stop.isCompleted) {
      _stop.complete();
    }
  }

  /// Waits [delay], or less if the feed stops meanwhile.
  Future<void> sleep(Duration delay) {
    final done = Completer<void>();
    final timer = Timer(delay, done.complete);
    stopSignal.whenComplete(() {
      timer.cancel();
      if (!done.isCompleted) {
        done.complete();
      }
    }).ignore();
    return done.future;
  }
}
