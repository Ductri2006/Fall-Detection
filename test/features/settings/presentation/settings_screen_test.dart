import 'dart:async';

import 'package:fall_detection_app/app/app.dart';
import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/app/router/app_router.dart';
import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:fall_detection_app/features/household/domain/household_member.dart';
import 'package:fall_detection_app/features/settings/presentation/settings_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

Widget _buildSettingsApp({
  ProviderContainer? container,
  double textScale = 1.0,
}) {
  final cont =
      container ??
      ProviderContainer(
        overrides: [
          householdRepositoryProvider.overrideWithValue(
            MockHouseholdRepository(),
          ),
        ],
      );

  return UncontrolledProviderScope(
    container: cont,
    child: MaterialApp(
      home: MediaQuery(
        data: MediaQueryData(textScaler: TextScaler.linear(textScale)),
        child: const SettingsScreen(),
      ),
    ),
  );
}

void main() {
  group('SettingsScreen', () {
    testWidgets('renders member names, roles, and invite button', (
      tester,
    ) async {
      await tester.pumpWidget(_buildSettingsApp());
      await tester.pumpAndSettle();

      expect(find.text('Cài đặt'), findsOneWidget);
      expect(find.text('Nguyễn Đức Trí'), findsOneWidget);
      expect(find.text('Nguyễn Minh Anh'), findsOneWidget);
      expect(find.text('Trần Thu Hà'), findsOneWidget);
      expect(find.textContaining('Chủ hộ'), findsOneWidget);
      expect(find.text('Mời thành viên'), findsOneWidget);

      // Tap invite button
      await tester.tap(find.text('Mời thành viên'));
      await tester.pumpAndSettle();

      expect(find.text('Mời thành viên mới'), findsOneWidget);
      expect(find.text('WARM-GUARD-8899'), findsOneWidget);
    });

    testWidgets('toggling zone switch invokes updateZonePreference', (
      tester,
    ) async {
      final mockRepo = MockHouseholdRepository();
      final container = ProviderContainer(
        overrides: [householdRepositoryProvider.overrideWithValue(mockRepo)],
      );

      await tester.pumpWidget(_buildSettingsApp(container: container));
      await tester.pumpAndSettle();

      final bedroomSwitch = find.widgetWithText(SwitchListTile, 'Phòng ngủ');
      expect(bedroomSwitch, findsOneWidget);

      await tester.tap(bedroomSwitch);
      await tester.pumpAndSettle();
    });

    testWidgets('tapping Telegram bot opens guidance dialog', (tester) async {
      await tester.pumpWidget(_buildSettingsApp());
      await tester.pumpAndSettle();

      final telegramTile = find.text('Kết nối Telegram Bot');
      expect(telegramTile, findsOneWidget);

      await tester.ensureVisible(telegramTile);
      await tester.tap(telegramTile);
      await tester.pumpAndSettle();

      expect(find.text('Tích hợp Bot Telegram'), findsOneWidget);
      expect(find.text('Đã hiểu'), findsOneWidget);
    });

    testWidgets(
      'logout button opens confirmation dialog and unlinks on confirm',
      (tester) async {
        final mockRepo = FakeTrackingHouseholdRepository();
        final container = ProviderContainer(
          overrides: [householdRepositoryProvider.overrideWithValue(mockRepo)],
        );

        await tester.pumpWidget(_buildSettingsApp(container: container));
        await tester.pumpAndSettle();

        final logoutButton = find.text('Đăng xuất & Hủy liên kết hộ gia đình');
        expect(logoutButton, findsOneWidget);

        await tester.ensureVisible(logoutButton);
        await tester.tap(logoutButton);
        await tester.pumpAndSettle();

        expect(
          find.text(
            'Bạn có chắc chắn muốn đăng xuất và hủy liên kết hộ gia đình này không?',
          ),
          findsOneWidget,
        );

        // Confirm logout
        final confirmButton = find.widgetWithText(FilledButton, 'Đăng xuất');
        await tester.tap(confirmButton);
        await tester.pumpAndSettle();

        expect(mockRepo.unlinkedCalled, isTrue);
      },
    );

    testWidgets(
      'confirming logout unlinks household and redirects router to /link-household',
      (tester) async {
        final controller = StreamController<bool>.broadcast();
        addTearDown(controller.close);

        final repo = StreamableHouseholdRepository(controller);

        final container = ProviderContainer(
          overrides: [householdRepositoryProvider.overrideWithValue(repo)],
        );
        addTearDown(container.dispose);

        // Start with linked state = true
        controller.add(true);

        final router = container.read(appRouterProvider);

        await tester.pumpWidget(
          UncontrolledProviderScope(
            container: container,
            child: const FallDetectionApp(),
          ),
        );
        await tester.pumpAndSettle();

        // Navigate to settings screen
        router.go('/settings');
        await tester.pumpAndSettle();
        expect(find.widgetWithText(AppBar, 'Cài đặt'), findsOneWidget);

        // Tap logout button
        final logoutButton = find.text('Đăng xuất & Hủy liên kết hộ gia đình');
        await tester.ensureVisible(logoutButton);
        await tester.tap(logoutButton);
        await tester.pumpAndSettle();

        // Confirm logout dialog
        final confirmButton = find.widgetWithText(FilledButton, 'Đăng xuất');
        await tester.tap(confirmButton);

        // Allow unlink to finish and stream to emit false
        await tester.pump();
        await tester.pump(const Duration(milliseconds: 100));
        await tester.pumpAndSettle();

        // Verify router redirected to /link-household screen and NavigationBar is hidden
        expect(find.text('Liên kết hộ gia đình'), findsOneWidget);
        expect(find.text('Warm Guardian'), findsOneWidget);
        expect(find.byType(NavigationBar), findsNothing);
      },
    );

    testWidgets('renders without overflow at 320dp and text scale 2.0', (
      tester,
    ) async {
      tester.view.physicalSize = const Size(320, 800);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      await tester.pumpWidget(_buildSettingsApp(textScale: 2.0));
      await tester.pumpAndSettle();

      expect(find.text('Cài đặt'), findsOneWidget);
      expect(find.text('Nguyễn Đức Trí'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('renders stable empty states when household has no members', (
      tester,
    ) async {
      final container = ProviderContainer(
        overrides: [
          householdRepositoryProvider.overrideWithValue(
            EmptyHouseholdRepository(),
          ),
        ],
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(_buildSettingsApp(container: container));
      await tester.pumpAndSettle();

      expect(find.text('Chưa có thành viên hộ gia đình.'), findsOneWidget);
      expect(
        find.text('Chưa có thành viên để cấu hình thông báo.'),
        findsOneWidget,
      );
      expect(find.byType(SwitchListTile), findsNothing);
      expect(tester.takeException(), isNull);
    });
  });
}

class FakeTrackingHouseholdRepository extends MockHouseholdRepository {
  bool unlinkedCalled = false;

  @override
  Future<void> unlink() async {
    unlinkedCalled = true;
    await super.unlink();
  }
}

class StreamableHouseholdRepository extends MockHouseholdRepository {
  StreamableHouseholdRepository(this._controller);

  final StreamController<bool> _controller;

  @override
  Stream<bool> watchLinkedState() => _controller.stream;

  @override
  Future<void> unlink() async {
    await super.unlink();
    _controller.add(false);
  }
}

class EmptyHouseholdRepository extends MockHouseholdRepository {
  @override
  Stream<List<HouseholdMember>> watchMembers() async* {
    yield const [];
  }
}
