import 'package:barber_house_demo/app/providers.dart';
import 'package:barber_house_demo/core/config/app_config.dart';
import 'package:barber_house_demo/core/di/core_providers.dart';
import 'package:barber_house_demo/features/chat/chat_providers.dart';
import 'package:barber_house_demo/features/chat/data/http_chat_repository.dart';
import 'package:barber_house_demo/features/staff_panel/data/http_staff_repository.dart';
import 'package:barber_house_demo/features/staff_panel/staff_providers.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import '../support/fake_api_server.dart';
import '../support/fixtures.dart';

void main() {
  late FakeApiServer server;
  late ProviderContainer container;

  setUp(() async {
    server = await FakeApiServer.start(fixturesDir: fixturesDir);
    container = ProviderContainer(
      overrides: [
        ...appOverrides,
        appConfigProvider.overrideWithValue(
          AppConfig(
            backendMode: BackendMode.http,
            apiBaseUrl: server.baseUrl.toString(),
            demoNow: DateTime.parse(AppConfig.defaultDemoNow),
          ),
        ),
      ],
    );
  });

  tearDown(() async {
    container.dispose();
    await server.close();
  });

  test('BACKEND=http wires both repositories to the API', () async {
    final chat = container.read(chatRepositoryProvider);
    final staff = container.read(staffRepositoryProvider);
    expect(chat, isA<HttpChatRepository>());
    expect(staff, isA<HttpStaffRepository>());

    final (name, message) = fixtureChatTurns()[2];
    expect(
      await chat.send(container.read(sessionIdProvider), message).toList(),
      readFixtureEvents('chat/$name.events.json'),
    );
    final appointments = await staff.watchAppointments().firstWhere(
      (list) => list.isNotEmpty,
    );
    expect(appointments.single.confirmationId, 'apt_0001');
  });
}
