import 'package:fall_detection_app/core/widgets/app_async_view.dart';
import 'package:fall_detection_app/core/widgets/empty_state.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('AppAsyncView widget', () {
    testWidgets('renders child widget when AsyncValue is data', (tester) async {
      const value = AsyncValue<String>.data('Content Data');

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: AppAsyncView<String>(
              value: value,
              builder: (data) => Text(data),
            ),
          ),
        ),
      );

      expect(find.text('Content Data'), findsOneWidget);
    });

    testWidgets(
      'renders default CircularProgressIndicator when AsyncValue is loading',
      (tester) async {
        const value = AsyncValue<String>.loading();

        await tester.pumpWidget(
          MaterialApp(
            home: Scaffold(
              body: AppAsyncView<String>(
                value: value,
                builder: (data) => Text(data),
              ),
            ),
          ),
        );

        expect(find.byType(CircularProgressIndicator), findsOneWidget);
      },
    );

    testWidgets('renders custom loadingWidget when provided', (tester) async {
      const value = AsyncValue<String>.loading();

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: AppAsyncView<String>(
              value: value,
              loadingWidget: const Text('Đang kết nối...'),
              builder: (data) => Text(data),
            ),
          ),
        ),
      );

      expect(find.text('Đang kết nối...'), findsOneWidget);
      expect(find.byType(CircularProgressIndicator), findsNothing);
    });

    testWidgets('renders EmptyState with errorTitle and triggers onRetry', (
      tester,
    ) async {
      final value = AsyncValue<String>.error(
        Exception('Network Failure'),
        StackTrace.current,
      );
      var retried = false;

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: AppAsyncView<String>(
              value: value,
              errorTitle: 'Lỗi tải dữ liệu',
              onRetry: () => retried = true,
              builder: (data) => Text(data),
            ),
          ),
        ),
      );

      expect(find.byType(EmptyState), findsOneWidget);
      expect(find.text('Lỗi tải dữ liệu'), findsOneWidget);
      expect(find.textContaining('Network Failure'), findsOneWidget);

      await tester.tap(find.text('Thử lại'));
      expect(retried, isTrue);
    });
  });
}
