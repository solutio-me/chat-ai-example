import 'dart:async';

import 'package:flutter/foundation.dart';

/// Remembers which items of a live list just arrived, so the panel can
/// highlight them for a while.
///
/// The first snapshot only primes the tracker: what is already there when the
/// panel opens is not "new". Every id seen after that stays fresh for
/// [duration], then [onExpired] runs so the owner can rebuild.
final class FreshItems {
  /// Creates a tracker whose highlight lasts [duration].
  FreshItems({required this.duration, required this.onExpired});

  /// How long a new item stays highlighted.
  final Duration duration;

  /// Called when an item stops being fresh.
  final VoidCallback onExpired;

  final _seen = <String>{};
  final _timers = <String, Timer>{};
  bool _primed = false;

  /// Feeds the ids of the latest snapshot.
  void update(Iterable<String> ids) {
    if (!_primed) {
      _primed = true;
      _seen.addAll(ids);
      return;
    }
    for (final id in ids) {
      if (_seen.add(id)) {
        _timers[id] = Timer(duration, () {
          _timers.remove(id);
          onExpired();
        });
      }
    }
  }

  /// Whether [id] arrived less than [duration] ago.
  bool isFresh(String id) => _timers.containsKey(id);

  /// Cancels the pending timers.
  void dispose() {
    for (final timer in _timers.values) {
      timer.cancel();
    }
    _timers.clear();
  }
}
