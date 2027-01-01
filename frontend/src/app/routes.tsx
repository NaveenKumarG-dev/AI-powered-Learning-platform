import { lazy, Suspense, type ReactNode } from 'react';
import { createBrowserRouter, Navigate } from 'react-router';
import { ProtectedRoute } from './components/ProtectedRoute';

const LoginPage = lazy(() => import('./pages/LoginPage'));
const SignUpPage = lazy(() => import('./pages/SignUpPage'));
const ForgotPasswordPage = lazy(() => import('./pages/ForgotPasswordPage'));
const ResetPasswordPage = lazy(() => import('./pages/ResetPasswordPage'));
const DashboardPage = lazy(() => import('./pages/DashboardPage'));
const ProgressPage = lazy(() => import('./pages/ProgressPage'));
const ModulesPage = lazy(() => import('./pages/ModulesPage'));
const SettingsPage = lazy(() => import('./pages/SettingsPage'));
const PopularCoursesPage = lazy(() => import('./pages/PopularCoursesPage'));
const MyCoursesPage = lazy(() => import('./pages/MyCoursesPage'));
const CoursePage = lazy(() => import('./pages/CoursePage'));
const TopicPage = lazy(() => import('./pages/TopicPage'));
const CodingAssessmentPage = lazy(() => import('./pages/CodingAssessmentPage'));
const PodcastPage = lazy(() => import('./pages/PodcastPage'));
const CourseDetailsPage = lazy(() => import('./pages/CourseDetailsPage'));
const CourseLayout = lazy(() =>
  import('./components/CourseLayout').then((m) => ({ default: m.CourseLayout }))
);
const AdminDashboardPage = lazy(() => import('./pages/AdminDashboardPage'));

function RouteFallback() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-[#faf8f4] text-neutral-600 text-sm">
      Loading workspace…
    </div>
  );
}

const withSuspense = (node: ReactNode) => (
  <Suspense fallback={<RouteFallback />}>{node}</Suspense>
);

const guard = (node: ReactNode, requireStaff = false) =>
  withSuspense(<ProtectedRoute requireStaff={requireStaff}>{node}</ProtectedRoute>);

export const router = createBrowserRouter([
  { path: '/', element: <Navigate to="/login" replace /> },
  { path: '/login', element: withSuspense(<LoginPage />) },
  { path: '/signup', element: withSuspense(<SignUpPage />) },
  { path: '/forgot-password', element: withSuspense(<ForgotPasswordPage />) },
  { path: '/reset-password', element: withSuspense(<ResetPasswordPage />) },
  { path: '/admin-dashboard', element: guard(<AdminDashboardPage />, true) },
  { path: '/dashboard', element: guard(<DashboardPage />) },
  { path: '/courses/popular', element: guard(<PopularCoursesPage />) },
  { path: '/courses/:courseId', element: guard(<CourseDetailsPage />) },
  { path: '/my-courses', element: guard(<MyCoursesPage />) },
  // PQA-02: Legacy static prototype routes redirected cleanly to the real catalog flow.
  { path: '/course-entry', element: <Navigate to="/courses/popular" replace /> },
  { path: '/learning-preference', element: <Navigate to="/courses/popular" replace /> },
  { path: '/assessment', element: <Navigate to="/courses/popular" replace /> },
  { path: '/learning-path', element: <Navigate to="/courses/popular" replace /> },
  { path: '/final-quiz', element: <Navigate to="/courses/popular" replace /> },
  { path: '/progress', element: guard(<ProgressPage />) },
  { path: '/modules', element: guard(<ModulesPage />) },
  { path: '/settings', element: guard(<SettingsPage />) },
  { path: '/podcast', element: guard(<PodcastPage />) },
  {
    path: '/course/:enrollmentId',
    element: guard(<CourseLayout />),
    children: [
      { index: true, element: withSuspense(<CoursePage />) },
      { path: 'module/:moduleIndex/topic/:topicIndex', element: withSuspense(<TopicPage />) },
      {
        path: 'module/:moduleIndex/topic/:topicIndex/coding/:problemId',
        element: withSuspense(<CodingAssessmentPage />),
      },
    ],
  },
]);
