import { createBrowserRouter, Navigate } from 'react-router';
import { ProtectedRoute } from './components/ProtectedRoute';
import LoginPage from './pages/LoginPage';
import SignUpPage from './pages/SignUpPage';
import ForgotPasswordPage from './pages/ForgotPasswordPage';
import ResetPasswordPage from './pages/ResetPasswordPage';
import DashboardPage from './pages/DashboardPage';
import ProgressPage from './pages/ProgressPage';
import ModulesPage from './pages/ModulesPage';
import SettingsPage from './pages/SettingsPage';
import PopularCoursesPage from './pages/PopularCoursesPage';
import MyCoursesPage from './pages/MyCoursesPage';
import CoursePage from './pages/CoursePage';
import TopicPage from './pages/TopicPage';
import CodingAssessmentPage from './pages/CodingAssessmentPage';
import PodcastPage from './pages/PodcastPage';
import CourseDetailsPage from './pages/CourseDetailsPage';
import { CourseLayout } from './components/CourseLayout';
import AdminDashboardPage from './pages/AdminDashboardPage';

const guard = (node: React.ReactNode, requireStaff = false) => (
  <ProtectedRoute requireStaff={requireStaff}>{node}</ProtectedRoute>
);

export const router = createBrowserRouter([
  { path: '/', element: <Navigate to="/login" replace /> },
  { path: '/login', Component: LoginPage },
  { path: '/signup', Component: SignUpPage },
  { path: '/forgot-password', Component: ForgotPasswordPage },
  { path: '/reset-password', Component: ResetPasswordPage },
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
      { index: true, Component: CoursePage },
      { path: 'module/:moduleIndex/topic/:topicIndex', Component: TopicPage },
      { path: 'module/:moduleIndex/topic/:topicIndex/coding/:problemId', Component: CodingAssessmentPage },
    ],
  },
]);
