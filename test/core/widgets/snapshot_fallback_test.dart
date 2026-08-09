import 'package:fall_detection_app/core/widgets/snapshot_fallback.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets(
    'placeholder preserves text scale 2.0 in a 248dp-wide 16:9 frame',
    (tester) async {
      await tester.pumpWidget(
        const MaterialApp(
          home: MediaQuery(
            data: MediaQueryData(textScaler: TextScaler.linear(2)),
            child: Scaffold(
              body: Center(
                child: SizedBox(width: 248, child: SnapshotFallback()),
              ),
            ),
          ),
        ),
      );

      expect(find.text('Hình ảnh không khả dụng'), findsOneWidget);
      expect(find.byIcon(Icons.videocam_off_outlined), findsNothing);
      expect(tester.takeException(), isNull);
    },
  );
}
