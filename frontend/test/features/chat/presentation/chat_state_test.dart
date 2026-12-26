import 'package:barber_house_demo/features/chat/presentation/chat_state.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('entries cannot be changed in place', () {
    final source = <ChatEntry>[
      const CustomerEntry(id: 1, ordinal: 1, text: 'Hi'),
    ];
    final state = ChatState(entries: source);
    source.add(const ErrorEntry(id: 2, message: 'Hi'));

    expect(state.entries, hasLength(1), reason: 'a copy, not the caller list');
    expect(
      () => state.entries.add(const ErrorEntry(id: 3, message: 'Hi')),
      throwsUnsupportedError,
    );
    expect(
      () => state.copyWith(entries: [...state.entries]).entries.removeLast(),
      throwsUnsupportedError,
    );
    expect(ChatState().entries.isEmpty, isTrue);
  });
}
