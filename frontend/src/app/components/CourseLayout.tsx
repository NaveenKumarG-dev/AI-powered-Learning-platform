import { useState, useEffect } from 'react';
import { Outlet, useParams, useNavigate, useLocation } from 'react-router';
import { useAppDispatch, useAppSelector } from '../../store';
import { fetchSyllabus, fetchLessonProgress, fetchQuizAttempts } from '../../store/slices/syllabusSlice';
import { CourseOutlineSidebar } from './CourseOutlineSidebar';
import { StudioPanel } from './StudioPanel';
import { Loader2, Menu, PanelRightOpen, X } from 'lucide-react';

export function CourseLayout() {
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const location = useLocation();
  const { enrollmentId } = useParams();
  const eId = enrollmentId || null;

  const { isAuthenticated } = useAppSelector((state) => state.auth);
  const { syllabus, loading, error, enrollmentId: storedEId } = useAppSelector(
    (state) => state.syllabus
  );

  const [leftCollapsed, setLeftCollapsed] = useState(false);
  const [rightCollapsed, setRightCollapsed] = useState(false);
  const [mobilePanel, setMobilePanel] = useState<'none' | 'outline' | 'studio'>('none');
  const isCodingAssessmentPage = location.pathname.includes('/coding/');

  useEffect(() => {
    setMobilePanel('none');
  }, [location.pathname]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMobilePanel('none');
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  useEffect(() => {
    if (eId && isAuthenticated && (!syllabus || String(storedEId) !== String(eId))) {
      dispatch(fetchSyllabus(eId)).then((action) => {
        if (fetchSyllabus.fulfilled.match(action)) {
          dispatch(fetchLessonProgress(eId));
          dispatch(fetchQuizAttempts(eId));
        }
      });
    }
  }, [eId, isAuthenticated, syllabus, storedEId, dispatch]);

  useEffect(() => {
    if (!isAuthenticated) {
      navigate('/login', { replace: true });
    }
  }, [isAuthenticated, navigate]);

  if (loading) {
    return (
      <div className="h-screen flex items-center justify-center bg-[#f4f1eb]">
        <div className="text-center">
          <Loader2 className="w-8 h-8 animate-spin text-neutral-800 mx-auto mb-3" />
          <p className="text-neutral-600 text-sm">Loading your course...</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="h-screen flex items-center justify-center bg-[#f4f1eb]">
        <div className="text-center max-w-md">
          <p className="text-red-700 font-medium mb-2">
            Failed to load course
          </p>
          <p className="text-neutral-600 text-sm mb-4">{error}</p>
          <button
            onClick={() => eId && dispatch(fetchSyllabus(eId))}
            className="px-4 py-2 bg-neutral-900 text-white rounded-lg hover:bg-neutral-800 transition-colors text-sm"
          >
            Try Again
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen lg:h-screen bg-[#f4f1eb] lg:p-4 flex flex-col">
      {/* Mobile / Tablet workspace bar */}
      <div className="lg:hidden sticky top-0 z-30 flex items-center justify-between gap-2 px-3 py-2.5 bg-[#fcfbf9] border-b border-black/10">
        <button
          type="button"
          onClick={() => setMobilePanel((p) => (p === 'outline' ? 'none' : 'outline'))}
          aria-label="Toggle course outline"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-black/10 bg-white text-xs font-medium text-neutral-800"
        >
          <Menu className="w-4 h-4" />
          Outline
        </button>
        <span className="text-xs font-semibold text-neutral-700 truncate">LearnPath Workspace</span>
        {!isCodingAssessmentPage ? (
          <button
            type="button"
            onClick={() => setMobilePanel((p) => (p === 'studio' ? 'none' : 'studio'))}
            aria-label="Toggle studio panel"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-black/10 bg-white text-xs font-medium text-neutral-800"
          >
            <PanelRightOpen className="w-4 h-4" />
            Studio
          </button>
        ) : (
          <div className="w-16" />
        )}
      </div>

      {/* Mobile overlay drawers */}
      {mobilePanel !== 'none' && (
        <div
          className="lg:hidden fixed inset-0 z-50 bg-black/40 flex"
          onClick={() => setMobilePanel('none')}
        >
          <div
            className={`relative h-full max-w-[90vw] bg-[#fcfbf9] shadow-2xl overflow-y-auto ${
              mobilePanel === 'studio' ? 'ml-auto' : 'mr-auto'
            }`}
            onClick={(e) => e.stopPropagation()}
          >
            <button
              type="button"
              onClick={() => setMobilePanel('none')}
              aria-label="Close panel"
              className="absolute top-3 right-3 z-10 p-1.5 rounded-lg bg-white/90 border border-black/10 text-neutral-700"
            >
              <X className="w-4 h-4" />
            </button>
            {mobilePanel === 'outline' ? (
              <CourseOutlineSidebar collapsed={false} onToggle={() => setMobilePanel('none')} />
            ) : (
              <StudioPanel collapsed={false} onToggle={() => setMobilePanel('none')} />
            )}
          </div>
        </div>
      )}

      <div className="flex-1 min-h-0 flex overflow-hidden lg:rounded-2xl lg:border border-black/10 bg-[#faf8f4] lg:shadow-sm">
        {/* Desktop Left: Course Outline Sidebar */}
        <div className="hidden lg:flex">
          <CourseOutlineSidebar
            collapsed={leftCollapsed}
            onToggle={() => setLeftCollapsed(!leftCollapsed)}
          />
        </div>

        {/* Center: Main Content */}
        <main className="flex-1 min-w-0 overflow-y-auto lg:border-x border-black/10">
          <Outlet />
        </main>

        {/* Desktop Right: Studio Panel (hidden on dedicated coding assessment page) */}
        {!isCodingAssessmentPage && (
          <div className="hidden lg:flex">
            <StudioPanel
              collapsed={rightCollapsed}
              onToggle={() => setRightCollapsed(!rightCollapsed)}
            />
          </div>
        )}
      </div>
    </div>
  );
}
