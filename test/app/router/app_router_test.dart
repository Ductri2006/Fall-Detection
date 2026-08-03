import 'package:fall_detection_app/app/app.dart';
import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/app/router/app_router.dart';
import 'package:fall_detection_app/features/household/data/household_repository.dart';
import 'package:fall_detection_app/features/household/domain/household_member.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class FakeUnlinkedHouseholdRepository implements HouseholdRepository {
  @override
  Stream<bool> watchLinkedState() async* {
    yield false;
  }

  @override
  Stream<List<HouseholdMember>> watchMembers() async* {
    yield [];
  }

  @override
  Future<void> linkWithPhone(String phoneNumber) async {}

  @override
  Future<void> updateZonePreference(
    String userId,
    String zoneId,
    bool enabled,
  ) async {}

  @override
  Future<void> unlink() async {}
}

void main() {
  testWidgets('shell routes render bottom NavigationBar', (tester) async {
    await tester.pumpWidget(const ProviderScope(child: FallDetectionApp()));
    await tester.pumpAndSettle();

    expect(find.byType(NavigationBar), findsOneWidget);
    expect(find.text('Trang chủ'), findsWidgets);

    // Tap Camera tab (use descendant finder to target NavigationBar only)
    await tester.tap(
      find.descendant(
        of: find.byType(NavigationBar),
        matching: find.text('Camera'),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.byType(NavigationBar), findsOneWidget);
    expect(find.text('Danh sách camera'), findsOneWidget);

    // Tap History tab
    await tester.tap(find.text('Lịch sử'));
    await tester.pumpAndSettle();
    expect(find.byType(NavigationBar), findsOneWidget);
    expect(find.text('Lịch sử sự kiện'), findsOneWidget);

    // Tap Settings tab
    await tester.tap(find.text('Cài đặt'));
    await tester.pumpAndSettle();
    expect(find.byType(NavigationBar), findsOneWidget);
    expect(find.text('Settings Stub'), findsOneWidget);
  });

  testWidgets('/cameras/:id/live and /events/:id DO NOT render NavigationBar', (
    tester,
  ) async {
    await tester.pumpWidget(const ProviderScope(child: FallDetectionApp()));
    await tester.pumpAndSettle();

    // Pump app router with initial location override or navigate
    final container = ProviderContainer();
    addTearDown(container.dispose);

    // Test live view route
    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: const FallDetectionApp(),
      ),
    );
    await tester.pumpAndSettle();

    final router = container.read(appRouterProvider);
    router.go('/cameras/cam_02/live?eventId=evt_001');
    await tester.pumpAndSettle();

    expect(find.text('Live View cam_02'), findsOneWidget);
    expect(find.byType(NavigationBar), findsNothing);

    // Test detail route
    router.go('/events/evt_001');
    await tester.pumpAndSettle();

    expect(find.text('Chi tiết sự kiện evt_001'), findsOneWidget);
    expect(find.byType(NavigationBar), findsNothing);
  });

  testWidgets('linkedState = false redirects to /link-household', (
    tester,
  ) async {
    final container = ProviderContainer(
      overrides: [
        householdRepositoryProvider.overrideWithValue(
          FakeUnlinkedHouseholdRepository(),
        ),
      ],
    );
    addTearDown(container.dispose);

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: const FallDetectionApp(),
      ),
    );

    // Allow watchLinkedState stream to emit false and router redirect to execute
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 100));
    await tester.pumpAndSettle();

    expect(find.text('Liên kết hộ gia đình'), findsOneWidget);
    expect(find.text('Link Household Stub'), findsOneWidget);
    expect(find.byType(NavigationBar), findsNothing);
  });
}
