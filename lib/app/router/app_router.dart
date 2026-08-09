import 'package:fall_detection_app/features/cameras/presentation/camera_list_screen.dart';
import 'package:fall_detection_app/features/cameras/presentation/live_view_screen.dart';
import 'package:fall_detection_app/features/events/presentation/event_detail_screen.dart';
import 'package:fall_detection_app/features/events/presentation/event_history_screen.dart';
import 'package:fall_detection_app/features/home/presentation/home_screen.dart';
import 'package:fall_detection_app/features/household/application/household_providers.dart';
import 'package:fall_detection_app/features/household/presentation/link_household_screen.dart';
import 'package:fall_detection_app/features/settings/presentation/settings_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

final rootNavigatorKey = GlobalKey<NavigatorState>(debugLabel: 'root');

final appRouterProvider = Provider<GoRouter>((ref) {
  final linkedState = ref.watch(householdLinkedProvider);

  return GoRouter(
    navigatorKey: rootNavigatorKey,
    initialLocation: '/home',
    redirect: (context, state) {
      final isLinked = linkedState.value ?? true;
      final isLinkRoute = state.matchedLocation == '/link-household';

      if (!isLinked && !isLinkRoute) {
        return '/link-household';
      }
      if (isLinked && isLinkRoute) {
        return '/home';
      }
      return null;
    },
    routes: [
      GoRoute(
        path: '/link-household',
        parentNavigatorKey: rootNavigatorKey,
        builder: (context, state) => const LinkHouseholdScreen(),
      ),
      StatefulShellRoute.indexedStack(
        builder: (context, state, navigationShell) {
          return AppShell(navigationShell: navigationShell);
        },
        branches: [
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: '/home',
                builder: (context, state) => const HomeScreen(),
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: '/cameras',
                builder: (context, state) => const CameraListScreen(),
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: '/events',
                builder: (context, state) => const EventHistoryScreen(),
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: '/settings',
                builder: (context, state) => const SettingsScreen(),
              ),
            ],
          ),
        ],
      ),
      GoRoute(
        path: '/cameras/:id/live',
        parentNavigatorKey: rootNavigatorKey,
        builder: (context, state) {
          final cameraId = state.pathParameters['id']!;
          final eventId = state.uri.queryParameters['eventId'];
          return LiveViewScreen(cameraId: cameraId, eventId: eventId);
        },
      ),
      GoRoute(
        path: '/events/:id',
        parentNavigatorKey: rootNavigatorKey,
        builder: (context, state) {
          final eventId = state.pathParameters['id']!;
          return EventDetailScreen(eventId: eventId);
        },
      ),
    ],
  );
});

class AppShell extends StatelessWidget {
  const AppShell({required this.navigationShell, super.key});

  final StatefulNavigationShell navigationShell;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: navigationShell,
      bottomNavigationBar: NavigationBar(
        selectedIndex: navigationShell.currentIndex,
        onDestinationSelected: (index) {
          navigationShell.goBranch(
            index,
            initialLocation: index == navigationShell.currentIndex,
          );
        },
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.home_outlined),
            selectedIcon: Icon(Icons.home),
            label: 'Trang chủ',
          ),
          NavigationDestination(
            icon: Icon(Icons.videocam_outlined),
            selectedIcon: Icon(Icons.videocam),
            label: 'Camera',
          ),
          NavigationDestination(
            icon: Icon(Icons.history_outlined),
            selectedIcon: Icon(Icons.history),
            label: 'Lịch sử',
          ),
          NavigationDestination(
            icon: Icon(Icons.settings_outlined),
            selectedIcon: Icon(Icons.settings),
            label: 'Cài đặt',
          ),
        ],
      ),
    );
  }
}
