import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import {
  BookOpen,
  Clock,
  Users,
  Loader2,
  AlertCircle,
  GraduationCap,
  CheckCircle,
  Copy,
  ChevronDown,
  ChevronRight,
  TrendingUp,
  Calendar
} from 'lucide-react';
import { Sidebar } from '../components/Sidebar';
import AssessmentDialog from '../components/AssessmentDialog';
import { courseAPI } from '../../services/api';
import type { Course } from '../../types/api';
import { Button } from '../components/ui/button';
import { Badge } from '../components/ui/badge';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '../components/ui/card';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '../components/ui/dialog';

interface CourseCurriculum {
  id?: string | number;
  user_identifier: string; // Anonymized like "Learner #1"
  enrolled_at?: string;
  knowledge_level: string;
  study_method: string;
  difficulty?: string;
  syllabus: {
    course_name: string;
    difficulty_level: string;
    modules: Array<{
      module_name: string;
      module_description: string;
      topics: Array<{
        topic_name: string;
        short_description: string;
        estimated_duration_minutes: number;
      }>;
    }>;
  };
}

const DIFFICULTY_COLORS: Record<string, string> = {
  beginner: 'bg-green-100 text-green-800',
  intermediate: 'bg-yellow-100 text-yellow-800',
  advanced: 'bg-red-100 text-red-800',
};

const KNOWLEDGE_COLORS: Record<string, string> = {
  none: 'bg-gray-100 text-gray-700',
  basic: 'bg-neutral-200 text-neutral-800',
  beginner: 'bg-neutral-200 text-neutral-800',
  intermediate: 'bg-purple-100 text-purple-700',
  advanced: 'bg-pink-100 text-pink-700',
};

export default function CourseDetailsPage() {
  const { courseId } = useParams<{ courseId: string }>();
  const navigate = useNavigate();
  const [course, setCourse] = useState<Course | null>(null);
  const [curricula, setCurricula] = useState<CourseCurriculum[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedCurricula, setExpandedCurricula] = useState<Set<string | number>>(new Set());
  const [expandedModules, setExpandedModules] = useState<Set<string>>(new Set());
  const [showCopyDialog, setShowCopyDialog] = useState(false);
  const [assessmentDialogOpen, setAssessmentDialogOpen] = useState(false);
  const [curriculumToCopy, setCurriculumToCopy] = useState<CourseCurriculum | null>(null);

  const loadCourseData = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);

      // Load course details
      const courseData = await courseAPI.get(courseId!);
      setCourse(courseData);

      // Load all curricula for this course
      const curriculaData = await courseAPI.getCourseEnrollments(courseId!);
      setCurricula(curriculaData.curricula || []);
    } catch (err: any) {
      console.error('Failed to load course data:', err);
      setError(err.response?.data?.error || 'Failed to load course details');
    } finally {
      setLoading(false);
    }
  }, [courseId]);

  useEffect(() => {
    if (courseId) {
      loadCourseData();
    }
  }, [courseId, loadCourseData]);

  const toggleCurriculum = (enrollmentId: string | number) => {
    const newExpanded = new Set(expandedCurricula);
    if (newExpanded.has(enrollmentId)) {
      newExpanded.delete(enrollmentId);
    } else {
      newExpanded.add(enrollmentId);
    }
    setExpandedCurricula(newExpanded);
  };

  const toggleModule = (key: string) => {
    const newExpanded = new Set(expandedModules);
    if (newExpanded.has(key)) {
      newExpanded.delete(key);
    } else {
      newExpanded.add(key);
    }
    setExpandedModules(newExpanded);
  };

  const handleUseCurriculum = (curriculum: CourseCurriculum) => {
    setCurriculumToCopy(curriculum);
    setShowCopyDialog(true);
  };

  const confirmUseCurriculum = () => {
    setShowCopyDialog(false);
    // Open assessment dialog to start enrollment with the selected curriculum
    setAssessmentDialogOpen(true);
  };

  const handleEnrollmentComplete = (enrollmentId: string | number) => {
    navigate(`/course/${enrollmentId}`);
  };

  const formatDate = (dateString?: string): string | null => {
    if (!dateString) return null;
    const parsed = new Date(dateString);
    if (Number.isNaN(parsed.getTime())) return null;
    return parsed.toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    });
  };

  const pluralize = (count: number, singular: string, plural?: string) =>
    `${count} ${count === 1 ? singular : (plural || `${singular}s`)}`;

  const formatHours = (minutes: number) => {
    const hours = Math.floor(minutes / 60);
    const mins = minutes % 60;
    return hours > 0 ? `${hours}h ${mins}m` : `${mins}m`;
  };

  const calculateTotalHours = (syllabus: CourseCurriculum['syllabus']) => {
    const totalMinutes = syllabus.modules.reduce((total, module) => {
      const moduleMinutes = module.topics.reduce((sum, topic) => {
        return sum + (topic.estimated_duration_minutes || 0);
      }, 0);
      return total + moduleMinutes;
    }, 0);
    return (totalMinutes / 60).toFixed(1);
  };

  if (loading) {
    return (
      <div className="app-shell">
        <Sidebar />
        <main className="app-main flex items-center justify-center">
          <Loader2 className="w-8 h-8 animate-spin text-neutral-700" />
        </main>
      </div>
    );
  }

  if (error || !course) {
    return (
      <div className="app-shell">
        <Sidebar />
        <main className="app-main flex items-center justify-center">
          <div className="text-center">
            <AlertCircle className="w-12 h-12 text-red-500 mx-auto mb-4" />
            <p className="text-red-600 mb-4">{error || 'Course not found'}</p>
            <Button onClick={() => navigate('/courses/popular')}>
              Back to Courses
            </Button>
          </div>
        </main>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <Sidebar />

      <main className="app-main p-4 sm:p-8">
        {/* Course Header */}
        <Card className="mb-8">
          <CardHeader>
            <div className="flex flex-col sm:flex-row items-start justify-between gap-4">
              <div className="flex-1 min-w-0">
                <div className="flex flex-wrap items-center gap-2 mb-3">
                  <Badge className={DIFFICULTY_COLORS[course.difficulty_level]}>
                    {course.difficulty_level}
                  </Badge>
                  <Badge variant="outline">{course.category}</Badge>
                </div>
                <CardTitle className="text-2xl sm:text-3xl mb-2">{course.title}</CardTitle>
                <CardDescription className="text-base">
                  {course.description}
                </CardDescription>
              </div>
              {course.thumbnail && (
                <img
                  src={course.thumbnail}
                  alt={course.title}
                  className="w-full sm:w-32 h-40 sm:h-32 object-cover rounded-lg shrink-0"
                />
              )}
            </div>

            <div className="flex flex-wrap items-center gap-4 sm:gap-6 mt-4 text-sm text-neutral-600">
              <div className="flex items-center gap-2">
                <Clock className="w-4 h-4" />
                <span>{pluralize(course.estimated_duration, 'minute')}</span>
              </div>
              <div className="flex items-center gap-2">
                <Users className="w-4 h-4" />
                <span>{curricula.length} enrolled</span>
              </div>
              {course.modules_count !== undefined && course.modules_count > 0 && (
                <div className="flex items-center gap-2">
                  <BookOpen className="w-4 h-4" />
                  <span>{pluralize(course.modules_count, 'module')}</span>
                </div>
              )}
            </div>
          </CardHeader>

          <CardContent>
            <Button
              className="bg-neutral-900 hover:bg-neutral-800 text-white"
              onClick={() => setAssessmentDialogOpen(true)}
            >
              <GraduationCap className="w-4 h-4 mr-2" />
              Enroll in This Course
            </Button>
          </CardContent>
        </Card>

        {/* Personalized Curricula Section */}
        <div className="mb-6">
          <h2 className="text-2xl font-bold text-neutral-900 mb-2">
            Personalized Learning Paths
          </h2>
          <p className="text-neutral-600">
            Preview anonymized examples of how learners structured this course. Start your own diagnostic assessment to generate a syllabus tailored to your level.
          </p>
        </div>

        {curricula.length === 0 ? (
          <Card>
            <CardContent className="py-12 text-center">
              <Users className="w-12 h-12 text-gray-400 mx-auto mb-4" />
              <h3 className="text-lg font-semibold text-neutral-900 mb-2">
                No Enrollments Yet
              </h3>
              <p className="text-neutral-600">
                Be the first to create a personalized curriculum for this course!
              </p>
            </CardContent>
          </Card>
        ) : (
          <div className="space-y-4">
            {curricula.map((curriculum, idx) => {
              const curriculumKey = curriculum.id ?? `${curriculum.user_identifier}-${idx}`;
              const isExpanded = expandedCurricula.has(curriculumKey);
              const enrolledDate = formatDate(curriculum.enrolled_at);

              return (
                <Card key={curriculumKey} className="overflow-hidden">
                  <CardHeader
                    className="cursor-pointer hover:bg-neutral-50 transition-colors"
                    onClick={() => toggleCurriculum(curriculumKey)}
                  >
                    <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
                      <div className="flex-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-2 mb-2">
                          <CardTitle className="text-xl flex items-center gap-2">
                            {isExpanded ? (
                              <ChevronDown className="w-5 h-5 text-neutral-500" />
                            ) : (
                              <ChevronRight className="w-5 h-5 text-neutral-500" />
                            )}
                            {curriculum.user_identifier}
                          </CardTitle>
                          <Badge className={`capitalize ${KNOWLEDGE_COLORS[curriculum.knowledge_level?.toLowerCase()] || 'bg-gray-100 text-gray-700'}`}>
                            {curriculum.knowledge_level} Level
                          </Badge>
                        </div>

                        <div className="flex flex-wrap items-center gap-4 sm:gap-6 text-sm text-neutral-600">
                          {enrolledDate && (
                            <div className="flex items-center gap-2">
                              <Calendar className="w-4 h-4" />
                              <span>Enrolled {enrolledDate}</span>
                            </div>
                          )}
                          <div className="flex items-center gap-2">
                            <BookOpen className="w-4 h-4" />
                            <span>{pluralize(curriculum.syllabus.modules.length, 'module')}</span>
                          </div>
                          <div className="flex items-center gap-2">
                            <Clock className="w-4 h-4" />
                            <span>~{calculateTotalHours(curriculum.syllabus)} hours</span>
                          </div>
                          <div className="flex items-center gap-2">
                            <TrendingUp className="w-4 h-4" />
                            <span>{curriculum.study_method}</span>
                          </div>
                        </div>
                      </div>

                      <div className="flex flex-wrap gap-2 shrink-0">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={(e) => {
                            e.stopPropagation();
                            toggleCurriculum(curriculumKey);
                          }}
                        >
                          {isExpanded ? 'Hide Preview' : 'Preview Path'}
                        </Button>
                        <Button
                          size="sm"
                          className="bg-neutral-900 hover:bg-neutral-800 text-white"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleUseCurriculum(curriculum);
                          }}
                        >
                          <Copy className="w-4 h-4 mr-2" />
                          Start My Diagnostic
                        </Button>
                      </div>
                    </div>
                  </CardHeader>

                  {isExpanded && (
                    <CardContent className="border-t bg-neutral-50">
                      <div className="space-y-4 mt-4">
                        {curriculum.syllabus.modules.map((module, moduleIndex) => {
                          const moduleKey = `${curriculumKey}-${moduleIndex}`;
                          const isModuleExpanded = expandedModules.has(moduleKey);
                          const totalMinutes = module.topics.reduce(
                            (sum, topic) => sum + topic.estimated_duration_minutes,
                            0
                          );

                          return (
                            <Card key={moduleIndex} className="bg-white">
                              <CardHeader
                                className="cursor-pointer hover:bg-neutral-50 transition-colors py-4"
                                onClick={() => toggleModule(moduleKey)}
                              >
                                <div className="flex items-start justify-between">
                                  <div className="flex-1">
                                    <CardTitle className="text-lg flex items-center gap-2">
                                      {isModuleExpanded ? (
                                        <ChevronDown className="w-4 h-4 text-neutral-500" />
                                      ) : (
                                        <ChevronRight className="w-4 h-4 text-neutral-500" />
                                      )}
                                      Module {moduleIndex + 1}: {module.module_name}
                                    </CardTitle>
                                    <CardDescription className="mt-1 ml-6">
                                      {module.module_description}
                                    </CardDescription>
                                  </div>
                                  <div className="flex items-center gap-2 text-sm text-neutral-600">
                                    <Clock className="w-4 h-4" />
                                    <span>{formatHours(totalMinutes)}</span>
                                  </div>
                                </div>
                              </CardHeader>

                              {isModuleExpanded && (
                                <CardContent className="pt-0 ml-6">
                                  <div className="space-y-3">
                                    {module.topics.map((topic, topicIndex) => (
                                      <div
                                        key={topicIndex}
                                        className="flex items-start justify-between p-3 bg-neutral-50 rounded-lg"
                                      >
                                        <div className="flex-1">
                                          <div className="flex items-center gap-2 mb-1">
                                            <CheckCircle className="w-4 h-4 text-green-600" />
                                            <h4 className="font-medium text-neutral-900">
                                              {topic.topic_name}
                                            </h4>
                                          </div>
                                          <p className="text-sm text-neutral-600 ml-6">
                                            {topic.short_description}
                                          </p>
                                        </div>
                                        <span className="text-sm text-neutral-500 whitespace-nowrap ml-4">
                                          {topic.estimated_duration_minutes} min
                                        </span>
                                      </div>
                                    ))}
                                  </div>
                                </CardContent>
                              )}
                            </Card>
                          );
                        })}
                      </div>
                    </CardContent>
                  )}
                </Card>
              );
            })}
          </div>
        )}
      </main>

      {/* Copy Curriculum Confirmation Dialog */}
      <Dialog open={showCopyDialog} onOpenChange={setShowCopyDialog}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Start Your Personalized Diagnostic</DialogTitle>
            <DialogDescription>
              You previewed {curriculumToCopy?.user_identifier}'s {curriculumToCopy?.knowledge_level} path
              ({pluralize(curriculumToCopy?.syllabus.modules.length || 0, 'module')}). Starting now will
              run a diagnostic assessment tailored specifically to you.
            </DialogDescription>
          </DialogHeader>
          <div className="py-4">
            <p className="text-sm text-neutral-600 mb-3">
              <strong>Note:</strong> Direct curriculum cloning is not yet supported by the backend API.
              Continuing will open the diagnostic pre-assessment so a fresh personalized syllabus is generated for your level.
            </p>
            {curriculumToCopy && (
              <div className="bg-neutral-100 border border-neutral-300 rounded-lg p-4">
                <div className="flex items-center gap-2 text-neutral-900 mb-2">
                  <BookOpen className="w-5 h-5" />
                  <span className="font-medium">Curriculum Preview</span>
                </div>
                <ul className="text-sm text-neutral-800 space-y-1 ml-7">
                  <li>• {curriculumToCopy.syllabus.modules.length} modules</li>
                  <li>• ~{calculateTotalHours(curriculumToCopy.syllabus)} hours total</li>
                  <li>• {curriculumToCopy.study_method} approach</li>
                  <li>• {curriculumToCopy.knowledge_level} difficulty level</li>
                </ul>
              </div>
            )}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setShowCopyDialog(false)}>
              Cancel
            </Button>
            <Button onClick={confirmUseCurriculum} className="bg-neutral-900 hover:bg-neutral-800">
              Continue to Assessment
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Assessment Dialog */}
      {course && (
        <AssessmentDialog
          open={assessmentDialogOpen}
          onOpenChange={setAssessmentDialogOpen}
          courseId={course.id}
          courseName={course.title}
          onEnrollmentComplete={handleEnrollmentComplete}
        />
      )}
    </div>
  );
}
