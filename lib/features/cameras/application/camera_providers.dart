import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/features/cameras/domain/camera.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

final camerasProvider = StreamProvider<List<Camera>>(
  (ref) => ref.watch(cameraRepositoryProvider).watchCameras(),
);

Camera? _findCameraById(List<Camera> cameras, String id) {
  for (final camera in cameras) {
    if (camera.cameraId == id) return camera;
  }
  return null;
}

final cameraByIdProvider = Provider.family<AsyncValue<Camera?>, String>((
  ref,
  id,
) {
  return ref
      .watch(camerasProvider)
      .whenData((cameras) => _findCameraById(cameras, id));
});
