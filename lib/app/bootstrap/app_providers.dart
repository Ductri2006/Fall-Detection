import 'package:fall_detection_app/core/platform/dialer_adapter.dart';
import 'package:fall_detection_app/features/cameras/data/camera_repository.dart';
import 'package:fall_detection_app/features/cameras/data/mock_camera_repository.dart';
import 'package:fall_detection_app/features/events/data/event_repository.dart';
import 'package:fall_detection_app/features/events/data/mock_event_repository.dart';
import 'package:fall_detection_app/features/household/data/household_repository.dart';
import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

final cameraRepositoryProvider = Provider<CameraRepository>(
  (ref) => MockCameraRepository(),
);

final householdRepositoryProvider = Provider<HouseholdRepository>((ref) {
  final repository = MockHouseholdRepository();
  ref.onDispose(repository.dispose);
  return repository;
});

final eventRepositoryProvider = Provider<EventRepository>(
  (ref) => MockEventRepository(),
);

final dialerAdapterProvider = Provider<DialerAdapter>(
  (ref) => const UrlLauncherDialerAdapter(),
);
