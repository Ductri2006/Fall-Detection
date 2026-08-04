import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/features/cameras/data/mock_camera_repository.dart';
import 'package:fall_detection_app/features/cameras/domain/camera.dart';
import 'package:fall_detection_app/features/cameras/presentation/live_view_screen.dart';
import 'package:fall_detection_app/features/events/data/mock_event_repository.dart';
import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

Widget _buildLiveViewApp({
  required String cameraId,
  String? eventId,
  ProviderContainer? container,
}) {
  final cont =
      container ??
      ProviderContainer(
        overrides: [
          cameraRepositoryProvider.overrideWithValue(MockCameraRepository()),
          eventRepositoryProvider.overrideWithValue(MockEventRepository()),
          householdRepositoryProvider.overrideWithValue(
            MockHouseholdRepository(),
          ),
        ],
      );

  return UncontrolledProviderScope(
    container: cont,
    child: MaterialApp(
      home: LiveViewScreen(cameraId: cameraId, eventId: eventId),
    ),
  );
}

void main() {
  group('LiveViewScreen base states', () {
    testWidgets('connected online camera shows Đang trực tiếp', (tester) async {
      await tester.pumpWidget(_buildLiveViewApp(cameraId: 'cam_01'));
      await tester.pumpAndSettle();

      expect(find.text('Camera phòng ngủ'), findsOneWidget);
      expect(find.text('Đang trực tiếp'), findsOneWidget);
      expect(find.byType(NavigationBar), findsNothing);
    });

    testWidgets(
      'offline camera shows Mất kết nối, latest snapshot time and Thử lại',
      (tester) async {
        await tester.pumpWidget(_buildLiveViewApp(cameraId: 'cam_03'));
        await tester.pumpAndSettle();

        expect(find.text('Camera cầu thang'), findsOneWidget);
        expect(find.text('Mất kết nối'), findsWidgets);
        expect(find.text('Thử lại'), findsOneWidget);
        expect(find.textContaining('Snapshot gần nhất:'), findsOneWidget);
      },
    );

    testWidgets('active event displays alert strip at top', (tester) async {
      await tester.pumpWidget(
        _buildLiveViewApp(cameraId: 'cam_03', eventId: 'evt_003'),
      );
      await tester.pumpAndSettle();

      // evt_003 is needsHelp at Cầu thang
      expect(find.textContaining('Đang cần hỗ trợ'), findsOneWidget);
    });

    testWidgets('unknown camera shows not-found state', (tester) async {
      await tester.pumpWidget(_buildLiveViewApp(cameraId: 'cam_unknown'));
      await tester.pumpAndSettle();

      expect(find.text('Không tìm thấy camera'), findsOneWidget);
    });

    testWidgets(
      'connecting state renders progress indicator with stable layout without overflow',
      (tester) async {
        final container = ProviderContainer(
          overrides: [
            cameraRepositoryProvider.overrideWithValue(
              FakeLoadingCameraRepository(),
            ),
            eventRepositoryProvider.overrideWithValue(MockEventRepository()),
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
          ],
        );
        addTearDown(container.dispose);

        await tester.pumpWidget(
          _buildLiveViewApp(cameraId: 'cam_01', container: container),
        );
        await tester.pump();

        // Assert progress indicator is rendered without layout overflow
        expect(find.byType(CircularProgressIndicator), findsOneWidget);
        expect(tester.takeException(), isNull);
      },
    );

    testWidgets('renders DecisionCards when camera has pending event', (
      tester,
    ) async {
      await tester.pumpWidget(
        _buildLiveViewApp(cameraId: 'cam_02', eventId: 'evt_001'),
      );
      await tester.pumpAndSettle();

      expect(find.byKey(const Key('decision_cards_region')), findsOneWidget);
      expect(find.text('Cần trợ giúp'), findsOneWidget);
      expect(find.text('Người thân an toàn'), findsOneWidget);
      expect(find.text('Đây là báo giả'), findsOneWidget);
    });
  });
}

class FakeLoadingCameraRepository extends MockCameraRepository {
  @override
  Stream<List<Camera>> watchCameras() {
    return const Stream.empty();
  }
}
