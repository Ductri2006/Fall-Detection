import 'package:fall_detection_app/app/app.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('App smoke test builds home shell', (WidgetTester tester) async {
    await tester.pumpWidget(const ProviderScope(child: FallDetectionApp()));
    await tester.pumpAndSettle();

    expect(find.text('Trang chủ'), findsWidgets);
  });
}
