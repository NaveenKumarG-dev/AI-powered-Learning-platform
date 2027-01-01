import { createBrowserRouter, Navigate } from 'react-router';
import { ProtectedRoute } from './components/ProtectedRoute';
import LoginPage from './pages/LoginPage';
import SignUpPage from './pages/SignUpPage';
import ForgotPasswordPage from './pages/ForgotPasswordPage';
import ResetPasswordPage from './pages/ResetPasswordPage';
import DashboardPage from './pages/DashboardPage';
import CourseEntryPage from './pages/CourseEntryPage';
import ProgressPage from './pages/ProgressPage';
import ModulesPage from './pages/ModulesPage';
import SettingsPage from './pages/SettingsPage';
import LearningPreferencePage from './pages/LearningPreferencePage';
import AssessmentPage from './pages/AssessmentPage';
import LearningPathPage from './pages/LearningPathPage';
import FinalQuizPage from './pages/FinalQuizPage';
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
  { path: '/course-entry', element: guard(<CourseEntryPage />) },
  { path: '/progress', element: guard(<ProgressPage />) },
  { path: '/modules', element: guard(<ModulesPage />) },
  { path: '/settings', element: guard(<SettingsPage />) },
  { path: '/learning-preference', element: guard(<LearningPreferencePage />) },
  { path: '/assessment', element: guard(<AssessmentPage />) },
  { path: '/learning-path', element: guard(<LearningPathPage />) },
  { path: '/final-quiz', element: guard(<FinalQuizPage />) },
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
