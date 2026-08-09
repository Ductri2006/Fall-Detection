import 'package:flutter/material.dart';

abstract final class AppColors {
  static const primaryTeal = Color(0xFF0D9488);
  static const primaryAction = Color(0xFF0F766E);
  static const canvas = Color(0xFFF8FAFC);
  static const warmCanvas = Color(0xFFFBFAF6);
  static const surface = Color(0xFFFFFFFF);
  static const textPrimary = Color(0xFF0F172A);
  static const textSecondary = Color(0xFF64748B);

  static const redSurfacePending = Color(0xFFFFF7F7);
  static const redSurfaceHelp = Color(0xFFFEE2E2);
  static const redInk = Color(0xFF991B1B);
  static const redAccent = Color(0xFFDC2626);

  static const amberSurface = Color(0xFFFEF3C7);
  static const amberInk = Color(0xFF92400E);
  static const amberAccent = Color(0xFFB45309);

  static const greenSurface = Color(0xFFDCFCE7);
  static const greenInk = Color(0xFF166534);
  // WCAG 2.1 AA: white text on greenAccent measures 5.02:1 (minimum 4.5:1).
  static const greenAccent = Color(0xFF15803D);

  static const graySurface = Color(0xFFE2E8F0);
  static const grayInk = Color(0xFF475569);
  static const grayAccent = Color(0xFF64748B);
  static const grayMuted = Color(0xFF94A3B8);
}
