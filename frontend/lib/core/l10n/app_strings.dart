import 'package:flutter/widgets.dart';

import '../domain/handoff_card.dart';
import '../format/demo_format.dart';
import 'ui_language.dart';

/// Every fixed text of the interface (chat and staff panel) in one language.
///
/// Read it with [AppStrings.of]. Text that comes from the backend (the
/// agent's replies, the handoff summary, service names) is never translated
/// here: the conversation keeps the customer's language.
///
/// Kept dependency-free on purpose (no `intl`, no code generation): three
/// small hand-written tables are easier to review than generated code, and
/// the build stays offline.
abstract class AppStrings {
  const AppStrings();

  /// English, the default and the recording language.
  static const AppStrings en = _En();

  /// Brazilian Portuguese.
  static const AppStrings ptBr = _PtBr();

  /// Spanish.
  static const AppStrings es = _Es();

  /// The strings of [language].
  static AppStrings forLanguage(UiLanguage language) => switch (language) {
    UiLanguage.en => en,
    UiLanguage.ptBr => ptBr,
    UiLanguage.es => es,
  };

  /// The strings of the nearest [AppStringsScope], or English without one.
  static AppStrings of(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<AppStringsScope>()?.strings ??
      en;

  /// The fixed label of the language picker, the same in every language
  /// (asked for verbatim by the ticket).
  static const languagePickerLabel = 'Idioma da interface';

  // Shell.

  String get chatSimulator;
  String get customerChatArea;
  String get staffPanelArea;

  // Chat.

  String get emptyChatTitle;
  String get emptyChatBody;
  String get inputHint;
  String get send;

  /// Who wrote a customer bubble, in its semantics label.
  String get you;

  /// The "typing..." label while [tool] runs (`null`: just thinking).
  String typing(String? tool);

  /// Semantics label of the typing bubble around [label].
  String typingSemantics(String label);

  /// Customer-facing label of a handoff reason.
  String handoffNoticeReason(HandoffReason reason);

  /// The centered "passed to a person" note in the chat.
  String passedToTeam(HandoffReason reason);

  String get errorGeneric;
  String get errorTooLong;
  String get tryAgain;

  String get bookingConfirmed;
  String get serviceLabel;
  String get whenLabel;
  String get priceLabel;

  /// Semantics label of the chat booking card.
  String bookingConfirmedFor(
    String customer,
    String service,
    String when,
    String price,
  );

  // Staff panel.

  String get staffPanelTitle;
  String get signedInAs;
  String get liveUpdatesPaused;
  String get handoffsTitle;
  String get handoffsSubtitle;
  String get noHandoffsTitle;
  String get noHandoffsMessage;
  String handoffQueueLabel(int count);
  String get couldNotLoadHandoffs;
  String get bookingsTitle;
  String get bookingsSubtitle;
  String get noBookingsTitle;
  String get noBookingsMessage;
  String bookingsLabel(int count);
  String get couldNotLoadBookings;
  String get retry;

  /// The pill of a card that just arrived.
  String get newPill;

  /// Staff-facing label of a handoff reason, such as `Refund`.
  String reasonLabel(HandoffReason reason);

  String get statusConfirmed;
  String get statusCancelled;
  String get newBooking;
  String customerLine(String customer);
  String serviceLine(String service, int minutes);
  String whenLine(String when);
  String priceLine(String price);
  String statusLine(String status);

  /// Short service line on the booking card, such as `Haircut · 30 min`.
  String serviceAndMinutes(String service, int minutes);

  String get unnamedCustomer;
  String get noBookingOnFile;
  String bookedLine(String service, String when);
  String get newHandoff;
  String handoffFor(String assignee);
  String reasonLine(String reason);
  String receivedAt(String time);
  String get statusQueued;
  String agentSummaryLine(String summary);
  String contextLine(String context);
  String queuedFor(String assignee);
  String get agentSummaryCaption;
  String get contextCaption;

  // Dates. Every function takes a business wall time (`BusinessTime.wall`).

  /// A time of day, such as `3:00 PM` (en) or `15:00` (pt-BR, es).
  String time(DateTime wall);

  /// A day, such as `Fri, Jun 19`.
  String day(DateTime wall);

  /// A day and a time, such as `Fri, Jun 19 · 3:00 PM`.
  String dayAndTime(DateTime wall) => '${day(wall)} · ${time(wall)}';

  /// Upper-case short weekday of the booking date block, such as `FRI`.
  String weekdayShort(DateTime wall);

  /// Whole US dollars, such as `$25` (prices are in dollars in every
  /// language: the business is in Phoenix).
  String usd(int amount) => DemoFormat.usd(amount);
}

/// Provides [strings] to the widgets below it.
class AppStringsScope extends InheritedWidget {
  /// Creates the scope.
  const AppStringsScope({
    required this.strings,
    required super.child,
    super.key,
  });

  /// The strings of the current interface language.
  final AppStrings strings;

  @override
  bool updateShouldNotify(AppStringsScope oldWidget) =>
      !identical(strings, oldWidget.strings);
}

String _twoDigits(int value) => value.toString().padLeft(2, '0');

String _time24(DateTime wall) =>
    '${_twoDigits(wall.hour)}:${_twoDigits(wall.minute)}';

final class _En extends AppStrings {
  const _En();

  static const _weekdays = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'];

  @override
  String get chatSimulator => 'Chat simulator';
  @override
  String get customerChatArea => 'Customer chat';
  @override
  String get staffPanelArea => 'Staff panel';

  @override
  String get emptyChatTitle => 'Chat with Barber House';
  @override
  String get emptyChatBody =>
      'Ask about our hours and prices, or book a haircut.';
  @override
  String get inputHint => 'Type a message';
  @override
  String get send => 'Send';
  @override
  String get you => 'You';

  @override
  String typing(String? tool) => switch (tool) {
    'get_free_slots' => 'Checking free times…',
    'book_appointment' => 'Booking your appointment…',
    'cancel_appointment' => 'Cancelling your appointment…',
    'handoff_to_human' => 'Contacting our team…',
    _ => 'typing…',
  };
  @override
  String typingSemantics(String label) => 'Barber House is $label';

  @override
  String handoffNoticeReason(HandoffReason reason) => switch (reason) {
    HandoffReason.refund => 'Refund request',
    HandoffReason.complaint => 'Complaint',
    HandoffReason.lateCancellation => 'Late cancellation',
    HandoffReason.outOfScope => 'Question for our team',
  };
  @override
  String passedToTeam(HandoffReason reason) =>
      'Passed to our team · ${handoffNoticeReason(reason)}';

  @override
  String get errorGeneric => 'Something went wrong, try again.';
  @override
  String get errorTooLong =>
      'Your message is too long. Please keep it under 2000 characters.';
  @override
  String get tryAgain => 'Try again';

  @override
  String get bookingConfirmed => 'Booking confirmed';
  @override
  String get serviceLabel => 'Service';
  @override
  String get whenLabel => 'When';
  @override
  String get priceLabel => 'Price';
  @override
  String bookingConfirmedFor(
    String customer,
    String service,
    String when,
    String price,
  ) => 'Booking confirmed for $customer: $service, $when, $price.';

  @override
  String get staffPanelTitle => 'Staff panel';
  @override
  String get signedInAs => 'Signed in as Sam (staff)';
  @override
  String get liveUpdatesPaused => 'Live updates paused. Reconnecting…';
  @override
  String get handoffsTitle => 'Handoffs';
  @override
  String get handoffsSubtitle => 'Cases the assistant passed to a person';
  @override
  String get noHandoffsTitle => 'No handoffs yet';
  @override
  String get noHandoffsMessage =>
      'When the assistant should not decide alone (a refund, '
      'a complaint), the case lands here with a summary.';
  @override
  String handoffQueueLabel(int count) => 'Handoff queue, $count queued';
  @override
  String get couldNotLoadHandoffs => 'Could not load the handoffs.';
  @override
  String get bookingsTitle => 'Bookings';
  @override
  String get bookingsSubtitle => 'Appointments the assistant booked';
  @override
  String get noBookingsTitle => 'No bookings yet';
  @override
  String get noBookingsMessage =>
      'Appointments booked in the chat show up here.';
  @override
  String bookingsLabel(int count) => 'Bookings, $count in total';
  @override
  String get couldNotLoadBookings => 'Could not load the bookings.';
  @override
  String get retry => 'Retry';
  @override
  String get newPill => 'New';

  @override
  String reasonLabel(HandoffReason reason) => switch (reason) {
    HandoffReason.refund => 'Refund',
    HandoffReason.complaint => 'Complaint',
    HandoffReason.lateCancellation => 'Late cancellation',
    HandoffReason.outOfScope => 'Out of scope',
  };

  @override
  String get statusConfirmed => 'Confirmed';
  @override
  String get statusCancelled => 'Cancelled';
  @override
  String get newBooking => 'New booking.';
  @override
  String customerLine(String customer) => 'Customer: $customer.';
  @override
  String serviceLine(String service, int minutes) =>
      'Service: $service, $minutes minutes.';
  @override
  String whenLine(String when) => 'When: $when.';
  @override
  String priceLine(String price) => 'Price: $price.';
  @override
  String statusLine(String status) => 'Status: ${status.toLowerCase()}.';
  @override
  String serviceAndMinutes(String service, int minutes) =>
      '$service · $minutes min';

  @override
  String get unnamedCustomer => 'Unnamed customer';
  @override
  String get noBookingOnFile => 'No booking on file';
  @override
  String bookedLine(String service, String when) => 'Booked: $service, $when';
  @override
  String get newHandoff => 'New handoff.';
  @override
  String handoffFor(String assignee) => 'Handoff for $assignee.';
  @override
  String reasonLine(String reason) => 'Reason: $reason.';
  @override
  String receivedAt(String time) => 'Received at $time.';
  @override
  String get statusQueued => 'Status: queued.';
  @override
  String agentSummaryLine(String summary) => 'Agent summary: $summary';
  @override
  String contextLine(String context) => 'Context: $context.';
  @override
  String queuedFor(String assignee) => 'Queued for $assignee';
  @override
  String get agentSummaryCaption => 'Agent summary';
  @override
  String get contextCaption => 'Context';

  @override
  String time(DateTime wall) => DemoFormat.time(wall);
  @override
  String day(DateTime wall) => DemoFormat.day(wall);
  @override
  String weekdayShort(DateTime wall) => _weekdays[wall.weekday - 1];
}

final class _PtBr extends AppStrings {
  const _PtBr();

  static const _weekdays = ['seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom'];
  static const _months = [
    'jan',
    'fev',
    'mar',
    'abr',
    'mai',
    'jun',
    'jul',
    'ago',
    'set',
    'out',
    'nov',
    'dez',
  ];

  @override
  String get chatSimulator => 'Simulador de chat';
  @override
  String get customerChatArea => 'Chat do cliente';
  @override
  String get staffPanelArea => 'Painel da equipe';

  @override
  String get emptyChatTitle => 'Converse com a Barber House';
  @override
  String get emptyChatBody =>
      'Pergunte sobre horários e preços, ou agende um corte.';
  @override
  String get inputHint => 'Digite uma mensagem';
  @override
  String get send => 'Enviar';
  @override
  String get you => 'Você';

  @override
  String typing(String? tool) => switch (tool) {
    'get_free_slots' => 'Consultando horários livres…',
    'book_appointment' => 'Agendando seu horário…',
    'cancel_appointment' => 'Cancelando seu horário…',
    'handoff_to_human' => 'Chamando nossa equipe…',
    _ => 'digitando…',
  };
  @override
  String typingSemantics(String label) => 'Barber House está $label';

  @override
  String handoffNoticeReason(HandoffReason reason) => switch (reason) {
    HandoffReason.refund => 'Pedido de reembolso',
    HandoffReason.complaint => 'Reclamação',
    HandoffReason.lateCancellation => 'Cancelamento em cima da hora',
    HandoffReason.outOfScope => 'Pergunta para a equipe',
  };
  @override
  String passedToTeam(HandoffReason reason) =>
      'Transferido para a equipe · ${handoffNoticeReason(reason)}';

  @override
  String get errorGeneric => 'Algo deu errado, tente de novo.';
  @override
  String get errorTooLong =>
      'Sua mensagem está longa demais. Use menos de 2000 caracteres.';
  @override
  String get tryAgain => 'Tentar de novo';

  @override
  String get bookingConfirmed => 'Agendamento confirmado';
  @override
  String get serviceLabel => 'Serviço';
  @override
  String get whenLabel => 'Quando';
  @override
  String get priceLabel => 'Preço';
  @override
  String bookingConfirmedFor(
    String customer,
    String service,
    String when,
    String price,
  ) => 'Agendamento confirmado para $customer: $service, $when, $price.';

  @override
  String get staffPanelTitle => 'Painel da equipe';
  @override
  String get signedInAs => 'Conectado como Sam (equipe)';
  @override
  String get liveUpdatesPaused =>
      'Atualizações ao vivo pausadas. Reconectando…';
  @override
  String get handoffsTitle => 'Transferências';
  @override
  String get handoffsSubtitle => 'Casos que o assistente passou a uma pessoa';
  @override
  String get noHandoffsTitle => 'Nenhuma transferência ainda';
  @override
  String get noHandoffsMessage =>
      'Quando o assistente não deve decidir sozinho (um reembolso, '
      'uma reclamação), o caso chega aqui com um resumo.';
  @override
  String handoffQueueLabel(int count) =>
      'Fila de transferências, $count na fila';
  @override
  String get couldNotLoadHandoffs =>
      'Não foi possível carregar as '
      'transferências.';
  @override
  String get bookingsTitle => 'Agendamentos';
  @override
  String get bookingsSubtitle => 'Horários que o assistente agendou';
  @override
  String get noBookingsTitle => 'Nenhum agendamento ainda';
  @override
  String get noBookingsMessage =>
      'Os horários agendados no chat aparecem aqui.';
  @override
  String bookingsLabel(int count) => 'Agendamentos, $count no total';
  @override
  String get couldNotLoadBookings =>
      'Não foi possível carregar os agendamentos.';
  @override
  String get retry => 'Tentar de novo';
  @override
  String get newPill => 'Novo';

  @override
  String reasonLabel(HandoffReason reason) => switch (reason) {
    HandoffReason.refund => 'Reembolso',
    HandoffReason.complaint => 'Reclamação',
    HandoffReason.lateCancellation => 'Cancelamento tardio',
    HandoffReason.outOfScope => 'Fora do escopo',
  };

  @override
  String get statusConfirmed => 'Confirmado';
  @override
  String get statusCancelled => 'Cancelado';
  @override
  String get newBooking => 'Novo agendamento.';
  @override
  String customerLine(String customer) => 'Cliente: $customer.';
  @override
  String serviceLine(String service, int minutes) =>
      'Serviço: $service, $minutes minutos.';
  @override
  String whenLine(String when) => 'Quando: $when.';
  @override
  String priceLine(String price) => 'Preço: $price.';
  @override
  String statusLine(String status) => 'Situação: ${status.toLowerCase()}.';
  @override
  String serviceAndMinutes(String service, int minutes) =>
      '$service · $minutes min';

  @override
  String get unnamedCustomer => 'Cliente sem nome';
  @override
  String get noBookingOnFile => 'Nenhum agendamento registrado';
  @override
  String bookedLine(String service, String when) => 'Agendado: $service, $when';
  @override
  String get newHandoff => 'Nova transferência.';
  @override
  String handoffFor(String assignee) => 'Transferência para $assignee.';
  @override
  String reasonLine(String reason) => 'Motivo: $reason.';
  @override
  String receivedAt(String time) => 'Recebida às $time.';
  @override
  String get statusQueued => 'Situação: na fila.';
  @override
  String agentSummaryLine(String summary) => 'Resumo do agente: $summary';
  @override
  String contextLine(String context) => 'Contexto: $context.';
  @override
  String queuedFor(String assignee) => 'Na fila de $assignee';
  @override
  String get agentSummaryCaption => 'Resumo do agente';
  @override
  String get contextCaption => 'Contexto';

  @override
  String time(DateTime wall) => _time24(wall);
  @override
  String day(DateTime wall) =>
      '${_weekdays[wall.weekday - 1]}, ${wall.day} de ${_months[wall.month - 1]}';
  @override
  String weekdayShort(DateTime wall) =>
      _weekdays[wall.weekday - 1].toUpperCase();
}

final class _Es extends AppStrings {
  const _Es();

  static const _weekdays = ['lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom'];
  static const _months = [
    'ene',
    'feb',
    'mar',
    'abr',
    'may',
    'jun',
    'jul',
    'ago',
    'sept',
    'oct',
    'nov',
    'dic',
  ];

  @override
  String get chatSimulator => 'Simulador de chat';
  @override
  String get customerChatArea => 'Chat del cliente';
  @override
  String get staffPanelArea => 'Panel del equipo';

  @override
  String get emptyChatTitle => 'Chatea con Barber House';
  @override
  String get emptyChatBody =>
      'Pregunta por nuestros horarios y precios, o reserva un corte.';
  @override
  String get inputHint => 'Escribe un mensaje';
  @override
  String get send => 'Enviar';
  @override
  String get you => 'Tú';

  @override
  String typing(String? tool) => switch (tool) {
    'get_free_slots' => 'Buscando horarios libres…',
    'book_appointment' => 'Reservando tu cita…',
    'cancel_appointment' => 'Cancelando tu cita…',
    'handoff_to_human' => 'Contactando a nuestro equipo…',
    _ => 'escribiendo…',
  };
  @override
  String typingSemantics(String label) => 'Barber House está $label';

  @override
  String handoffNoticeReason(HandoffReason reason) => switch (reason) {
    HandoffReason.refund => 'Solicitud de reembolso',
    HandoffReason.complaint => 'Reclamo',
    HandoffReason.lateCancellation => 'Cancelación tardía',
    HandoffReason.outOfScope => 'Consulta para el equipo',
  };
  @override
  String passedToTeam(HandoffReason reason) =>
      'Derivado a nuestro equipo · ${handoffNoticeReason(reason)}';

  @override
  String get errorGeneric => 'Algo salió mal, inténtalo de nuevo.';
  @override
  String get errorTooLong =>
      'Tu mensaje es demasiado largo. Usa menos de 2000 caracteres.';
  @override
  String get tryAgain => 'Reintentar';

  @override
  String get bookingConfirmed => 'Reserva confirmada';
  @override
  String get serviceLabel => 'Servicio';
  @override
  String get whenLabel => 'Cuándo';
  @override
  String get priceLabel => 'Precio';
  @override
  String bookingConfirmedFor(
    String customer,
    String service,
    String when,
    String price,
  ) => 'Reserva confirmada para $customer: $service, $when, $price.';

  @override
  String get staffPanelTitle => 'Panel del equipo';
  @override
  String get signedInAs => 'Sesión iniciada como Sam (equipo)';
  @override
  String get liveUpdatesPaused =>
      'Actualizaciones en vivo en pausa. Reconectando…';
  @override
  String get handoffsTitle => 'Derivaciones';
  @override
  String get handoffsSubtitle => 'Casos que el asistente pasó a una persona';
  @override
  String get noHandoffsTitle => 'Aún no hay derivaciones';
  @override
  String get noHandoffsMessage =>
      'Cuando el asistente no debe decidir solo (un reembolso, '
      'un reclamo), el caso llega aquí con un resumen.';
  @override
  String handoffQueueLabel(int count) => 'Cola de derivaciones, $count en cola';
  @override
  String get couldNotLoadHandoffs => 'No se pudieron cargar las derivaciones.';
  @override
  String get bookingsTitle => 'Reservas';
  @override
  String get bookingsSubtitle => 'Citas que reservó el asistente';
  @override
  String get noBookingsTitle => 'Aún no hay reservas';
  @override
  String get noBookingsMessage =>
      'Las citas reservadas en el chat aparecen '
      'aquí.';
  @override
  String bookingsLabel(int count) => 'Reservas, $count en total';
  @override
  String get couldNotLoadBookings => 'No se pudieron cargar las reservas.';
  @override
  String get retry => 'Reintentar';
  @override
  String get newPill => 'Nuevo';

  @override
  String reasonLabel(HandoffReason reason) => switch (reason) {
    HandoffReason.refund => 'Reembolso',
    HandoffReason.complaint => 'Reclamo',
    HandoffReason.lateCancellation => 'Cancelación tardía',
    HandoffReason.outOfScope => 'Fuera de alcance',
  };

  @override
  String get statusConfirmed => 'Confirmada';
  @override
  String get statusCancelled => 'Cancelada';
  @override
  String get newBooking => 'Nueva reserva.';
  @override
  String customerLine(String customer) => 'Cliente: $customer.';
  @override
  String serviceLine(String service, int minutes) =>
      'Servicio: $service, $minutes minutos.';
  @override
  String whenLine(String when) => 'Cuándo: $when.';
  @override
  String priceLine(String price) => 'Precio: $price.';
  @override
  String statusLine(String status) => 'Estado: ${status.toLowerCase()}.';
  @override
  String serviceAndMinutes(String service, int minutes) =>
      '$service · $minutes min';

  @override
  String get unnamedCustomer => 'Cliente sin nombre';
  @override
  String get noBookingOnFile => 'Sin reservas registradas';
  @override
  String bookedLine(String service, String when) =>
      'Reservado: $service, $when';
  @override
  String get newHandoff => 'Nueva derivación.';
  @override
  String handoffFor(String assignee) => 'Derivación para $assignee.';
  @override
  String reasonLine(String reason) => 'Motivo: $reason.';
  @override
  String receivedAt(String time) => 'Recibida a las $time.';
  @override
  String get statusQueued => 'Estado: en cola.';
  @override
  String agentSummaryLine(String summary) => 'Resumen del agente: $summary';
  @override
  String contextLine(String context) => 'Contexto: $context.';
  @override
  String queuedFor(String assignee) => 'En la cola de $assignee';
  @override
  String get agentSummaryCaption => 'Resumen del agente';
  @override
  String get contextCaption => 'Contexto';

  @override
  String time(DateTime wall) => _time24(wall);
  @override
  String day(DateTime wall) =>
      '${_weekdays[wall.weekday - 1]}, ${wall.day} de ${_months[wall.month - 1]}';
  @override
  String weekdayShort(DateTime wall) =>
      _weekdays[wall.weekday - 1].toUpperCase();
}
