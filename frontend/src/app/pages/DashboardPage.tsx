import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router';
import { Sidebar } from '../components/Sidebar';
import { BookOpen, TrendingUp, Clock, Award, Loader2, ChevronDown, ChevronUp } from 'lucide-react';
import { useAppDispatch, useAppSelector } from '../../store';
import { fetchDashboard } from '../../store/slices/courseSlice';

export default function DashboardPage() {
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const { dashboard, loading } = useAppSelector((state) => state.course);
  const { user, isAuthenticated } = useAppSelector((state) => state.auth);
  const [showAllActivities, setShowAllActivities] = useState(false);

  useEffect(() => {
    if (!isAuthenticated) {
      navigate('/login');
      return;
    }
    dispatch(fetchDashboard());
  }, [dispatch, isAuthenticated, navigate]);

  if (loading && !dashboard) {
    return (
      <div className="app-shell">
        <Sidebar />
        <main className="app-main flex items-center justify-center">
          <Loader2 className="w-8 h-8 animate-spin text-neutral-700" />
        </main>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <Sidebar />

      <main className="app-main">
        <div className="app-content">
          {/* Header */}
          <div className="mb-8">
            <h1 className="text-4xl font-semibold text-neutral-900 mb-2">
              Welcome back, {user?.first_name || 'Learner'}!
            </h1>
            <p className="text-neutral-600 text-lg">Here's your learning overview</p>
          </div>

          {/* Stats Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
            <div className="surface-card p-6">
              <div className="flex items-center gap-4">
                <div className="w-12 h-12 bg-neutral-200 rounded-xl flex items-center justify-center">
                  <BookOpen className="w-6 h-6 text-neutral-700" />
                </div>
                <div>
                  <p className="text-neutral-600 text-sm">Active Courses</p>
                  <p className="text-2xl font-bold text-neutral-900">
                    {dashboard?.stats?.active_courses || 0}
                  </p>
                </div>
              </div>
            </div>

            <div className="surface-card p-6">
              <div className="flex items-center gap-4">
                <div className="w-12 h-12 bg-green-100 rounded-xl flex items-center justify-center">
                  <TrendingUp className="w-6 h-6 text-green-600" />
                </div>
                <div>
                  <p className="text-neutral-600 text-sm">Overall Progress</p>
                  <p className="text-2xl font-bold text-neutral-900">
                    {dashboard?.stats?.average_progress || 0}%
                  </p>
                </div>
              </div>
            </div>

            <div className="surface-card p-6">
              <div className="flex items-center gap-4">
                <div className="w-12 h-12 bg-purple-100 rounded-xl flex items-center justify-center">
                  <Clock className="w-6 h-6 text-purple-600" />
                </div>
                <div>
                  <p className="text-neutral-600 text-sm">Learning Hours</p>
                  <p className="text-2xl font-bold text-neutral-900">
                    {dashboard?.stats?.study_time_hours || 0}h
                  </p>
                </div>
              </div>
            </div>

            <div className="surface-card p-6">
              <div className="flex items-center gap-4">
                <div className="w-12 h-12 bg-orange-100 rounded-xl flex items-center justify-center">
                  <Award className="w-6 h-6 text-orange-600" />
                </div>
                <div>
                  <p className="text-neutral-600 text-sm">Achievements</p>
                  <p className="text-2xl font-bold text-neutral-900">
                    {dashboard?.stats?.achievements_earned || 0}
                  </p>
                </div>
              </div>
            </div>
          </div>

          {/* Recent Activity */}
          <div className="surface-card p-8 mb-8">
            <h2 className="text-2xl font-semibold text-neutral-900 mb-6">Recent Activity</h2>
            <div className="space-y-4">
              {dashboard?.recent_activities && dashboard.recent_activities.length > 0 ? (
                <>
                  {(showAllActivities
                    ? dashboard.recent_activities
                    : dashboard.recent_activities.slice(0, 3)
                  ).map((activity) => (
                    <div key={activity.id} className="flex items-center gap-4 p-4 bg-neutral-50 rounded-xl">
                      <div className="w-2 h-2 rounded-full bg-neutral-900"></div>
                      <div className="flex-1">
                        <p className="text-neutral-900 font-medium">{activity.title || activity.description}</p>
                        <p className="text-sm text-neutral-500">
                          {new Date(activity.created_at).toLocaleString()}
                        </p>
                      </div>
                    </div>
                  ))}
                  {dashboard.recent_activities.length > 3 && (
                    <button
                      onClick={() => setShowAllActivities((prev) => !prev)}
                      className="flex items-center gap-2 mx-auto mt-2 px-4 py-2 text-sm font-medium text-neutral-700 hover:text-neutral-900 hover:bg-neutral-100 rounded-lg transition-colors"
                    >
                      {showAllActivities ? (
                        <><ChevronUp className="w-4 h-4" /> Show Less</>
                      ) : (
                        <><ChevronDown className="w-4 h-4" /> View More ({dashboard.recent_activities.length - 3} more)</>
                      )}
                    </button>
                  )}
                </>
              ) : (
                <p className="text-neutral-500 text-center py-4">No recent activity</p>
              )}
            </div>
          </div>

          {/* Continue Learning */}
          <div className="surface-card p-8">
            <h2 className="text-2xl font-semibold text-neutral-900 mb-6">Continue Learning</h2>

            {dashboard?.active_enrollments && dashboard.active_enrollments.length > 0 ? (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                {dashboard.active_enrollments.map((enrollment) => (
                  <div
                    key={enrollment.id}
                    className="border border-neutral-200 rounded-xl p-6 hover:shadow-lg transition-all cursor-pointer group"
                    onClick={() => navigate(`/course/${enrollment.id}`)}
                  >
                    <div className="flex items-start justify-between mb-4">
                      <h3 className="text-lg font-semibold text-neutral-900 line-clamp-1">
                        {enrollment.course.title || enrollment.course.name}
                      </h3>
                      <BookOpen className="w-5 h-5 text-neutral-700" />
                    </div>

                    <div className="mb-4">
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-sm text-neutral-600">Progress</span>
                        <span className="text-sm font-medium text-neutral-900">
                          {enrollment.overall_progress || 0}%
                        </span>
                      </div>
                      <div className="w-full h-2 bg-gray-100 rounded-full overflow-hidden">
                        <div
                          className="h-full bg-neutral-900 transition-all duration-300 group-hover:bg-neutral-800"
                          style={{ width: `${enrollment.overall_progress || 0}%` }}
                        />
                      </div>
                    </div>

                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        navigate(`/course/${enrollment.id}`);
                      }}
                      className="w-full py-2 bg-gray-900 text-white rounded-lg hover:bg-gray-800 transition-all text-sm font-medium"
                    >
                      Continue Learning
                    </button>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-center py-8 bg-neutral-50 rounded-xl border-2 border-dashed border-neutral-200">
                <p className="text-neutral-500 mb-4">You haven't enrolled in any courses yet.</p>
                <button
                  onClick={() => navigate('/courses/popular')}
                  className="px-6 py-2 bg-neutral-900 text-white rounded-lg hover:bg-neutral-800 transition-colors font-medium"
                >
                  Browse Courses
                </button>
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
