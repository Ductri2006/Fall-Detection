import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/core/platform/dialer_adapter.dart';
import 'package:fall_detection_app/features/events/data/mock_event_repository.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/emergency_bottom_sheet.dart';
import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('EmergencyBottomSheet widget', () {
    testWidgets('renders 115 and eligible household members', (tester) async {
      final fakeDialer = FakeDialerAdapter();
      final container = ProviderContainer(
        overrides: [
          householdRepositoryProvider.overrideWithValue(
            MockHouseholdRepository(),
          ),
          dialerAdapterProvider.overrideWithValue(fakeDialer),
        ],
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(
        UncontrolledProviderScope(
          container: container,
          child: MaterialApp(
            home: Scaffold(
              body: EmergencyBottomSheet(
                onContactSelected: (target, phone) async {},
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Danh sách liên hệ khẩn cấp'), findsOneWidget);
      expect(find.text('Gọi cấp cứu 115'), findsOneWidget);

      // Members with canReceiveEmergencyCalls == true in MockHouseholdRepository
      expect(find.text('Nguyễn Minh Anh'), findsOneWidget);
      expect(find.text('Trần Thu Hà'), findsOneWidget);

      // Current user (Nguyễn Đức Trí) must be excluded from emergency list
      expect(find.text('Nguyễn Đức Trí'), findsNothing);
    });

    testWidgets(
      'tapping 115 calls onContactSelected and opens dialer with 115',
      (tester) async {
        final fakeDialer = FakeDialerAdapter();
        final container = ProviderContainer(
          overrides: [
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
            dialerAdapterProvider.overrideWithValue(fakeDialer),
          ],
        );
        addTearDown(container.dispose);

        String? selectedTarget;
        String? selectedPhone;

        await tester.pumpWidget(
          UncontrolledProviderScope(
            container: container,
            child: MaterialApp(
              home: Scaffold(
                body: EmergencyBottomSheet(
                  onContactSelected: (target, phone) async {
                    selectedTarget = target;
                    selectedPhone = phone;
                  },
                ),
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();

        await tester.tap(find.text('Gọi cấp cứu 115'));
        await tester.pumpAndSettle();

        expect(selectedTarget, '115');
        expect(selectedPhone, '115');
        expect(fakeDialer.lastOpenedPhoneNumber, '115');
      },
    );

    testWidgets(
      'tapping family member calls onContactSelected and opens dialer with member phone',
      (tester) async {
        final fakeDialer = FakeDialerAdapter();
        final container = ProviderContainer(
          overrides: [
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
            dialerAdapterProvider.overrideWithValue(fakeDialer),
          ],
        );
        addTearDown(container.dispose);

        String? selectedTarget;
        String? selectedPhone;

        await tester.pumpWidget(
          UncontrolledProviderScope(
            container: container,
            child: MaterialApp(
              home: Scaffold(
                body: EmergencyBottomSheet(
                  onContactSelected: (target, phone) async {
                    selectedTarget = target;
                    selectedPhone = phone;
                  },
                ),
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();

        await tester.tap(find.text('Nguyễn Minh Anh'));
        await tester.pumpAndSettle();

        expect(selectedTarget, 'user_minh_anh');
        expect(selectedPhone, '+84912345678');
        expect(fakeDialer.lastOpenedPhoneNumber, '+84912345678');
      },
    );

    testWidgets(
      'dismissing sheet without contact selection makes zero repository calls',
      (tester) async {
        final mockEvents = MockEventRepository();
        final container = ProviderContainer(
          overrides: [
            eventRepositoryProvider.overrideWithValue(mockEvents),
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
          ],
        );
        addTearDown(container.dispose);

        await tester.pumpWidget(
          UncontrolledProviderScope(
            container: container,
            child: MaterialApp(
              home: Scaffold(
                body: Builder(
                  builder: (context) => ElevatedButton(
                    onPressed: () {
                      showModalBottomSheet<void>(
                        context: context,
                        builder: (_) => EmergencyBottomSheet(
                          onContactSelected: (target, phone) async {},
                        ),
                      );
                    },
                    child: const Text('Open Sheet'),
                  ),
                ),
              ),
            ),
          ),
        );

        // Open sheet
        await tester.tap(find.text('Open Sheet'));
        await tester.pumpAndSettle();
        expect(find.text('Danh sách liên hệ khẩn cấp'), findsOneWidget);

        // Dismiss sheet by barrier tap
        await tester.tapAt(const Offset(10, 10));
        await tester.pumpAndSettle();

        // Verify sheet closed
        expect(find.text('Danh sách liên hệ khẩn cấp'), findsNothing);

        // Event status of pending event evt_001 remains pending
        final evt = await mockEvents.getEventById('evt_001');
        expect(evt?.status, FallEventStatus.pending);
      },
    );
  });
}
