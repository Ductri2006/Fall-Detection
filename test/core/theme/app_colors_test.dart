import 'dart:math' as math;

import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

double _linear(double channel) {
  final value = channel / 255;
  return value <= 0.04045
      ? value / 12.92
      : math.pow((value + 0.055) / 1.055, 2.4).toDouble();
}

double _luminance(Color color) {
  return 0.2126 * _linear(color.r * 255) +
      0.7152 * _linear(color.g * 255) +
      0.0722 * _linear(color.b * 255);
}

double _contrast(Color a, Color b) {
  final l1 = _luminance(a);
  final l2 = _luminance(b);
  final light = l1 > l2 ? l1 : l2;
  final dark = l1 > l2 ? l2 : l1;
  return (light + 0.05) / (dark + 0.05);
}

void main() {
  test('status ink colors meet AA on their surfaces', () {
    expect(
      _contrast(AppColors.redInk, AppColors.redSurfacePending),
      greaterThanOrEqualTo(4.5),
    );
    expect(
      _contrast(AppColors.redInk, AppColors.redSurfaceHelp),
      greaterThanOrEqualTo(4.5),
    );
    expect(
      _contrast(AppColors.amberInk, AppColors.amberSurface),
      greaterThanOrEqualTo(4.5),
    );
    expect(
      _contrast(AppColors.greenInk, AppColors.greenSurface),
      greaterThanOrEqualTo(4.5),
    );
    expect(
      _contrast(AppColors.grayInk, AppColors.graySurface),
      greaterThanOrEqualTo(4.5),
    );
  });

  test('status accents meet non-text contrast on surfaces', () {
    expect(
      _contrast(AppColors.redAccent, AppColors.redSurfacePending),
      greaterThanOrEqualTo(3),
    );
    expect(
      _contrast(AppColors.redAccent, AppColors.redSurfaceHelp),
      greaterThanOrEqualTo(3),
    );
    expect(
      _contrast(AppColors.amberAccent, AppColors.amberSurface),
      greaterThanOrEqualTo(3),
    );
    expect(
      _contrast(AppColors.greenAccent, AppColors.greenSurface),
      greaterThanOrEqualTo(3),
    );
    expect(
      _contrast(AppColors.grayAccent, AppColors.graySurface),
      greaterThanOrEqualTo(3),
    );
  });

  test('filled action colors support white text', () {
    expect(
      _contrast(Colors.white, AppColors.primaryAction),
      greaterThanOrEqualTo(4.5),
    );
    expect(
      _contrast(Colors.white, AppColors.redAccent),
      greaterThanOrEqualTo(4.5),
    );
    expect(
      _contrast(Colors.white, AppColors.greenAccent),
      greaterThanOrEqualTo(4.5),
    );
  });
}
