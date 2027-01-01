import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { Sidebar } from '../components/Sidebar';
import AssessmentDialog from '../components/AssessmentDialog';
import {
  BookOpen,
  Clock,
  TrendingUp,
  Plus,
  Loader2,
  Filter,
  Search,
  GraduationCap,
  ChevronDown,
  ChevronRight
} from 'lucide-react';
import { useAppSelector } from '../../store';
import { courseAPI, coursePlanningAPI } from '../../services/api';
import { Course } from '../../types/api';
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '../components/ui/card';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '../components/ui/dialog';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../components/ui/select';

const CATEGORY_LABELS: Record<string, string> = {
  web_dev: 'Web Development',
  data_science: 'Data Science',
  ai_ml: 'AI & ML',
  mobile_dev: 'Mobile Development',
  cloud: 'Cloud Computing',
  mathematics: 'Mathematics & Statistics',
  biology: 'Biology',
  physics: 'Physics',
  business: 'Business & Product',
  design: 'Design',
  devops: 'DevOps',
  cybersecurity: 'Cybersecurity',
  blockchain: 'Blockchain',
  other: 'Other',
};

const DIFFICULTY_COLORS: Record<string, string> = {
  beginner: 'bg-green-100 text-green-800',
  intermediate: 'bg-yellow-100 text-yellow-800',
  advanced: 'bg-red-100 text-red-800',
};

export default function PopularCoursesPage() {
  const navigate = useNavigate();
  const { isAuthenticated } = useAppSelector((state) => state.auth);
  const [courses, setCourses] = useState<Course[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');
  const [dialogOpen, setDialogOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [planningStatus, setPlanningStatus] = useState<string>('');

  // Assessment dialog state
  const [assessmentDialogOpen, setAssessmentDialogOpen] = useState(false);
  const [selectedCourse, setSelectedCourse] = useState<Course | null>(null);

  // Grouping state - start with all groups expanded
  const [expandedGroups, setExpandedGroups] = useState<Set<string>>(new Set());

  // Form state
  const [formData, setFormData] = useState<{
    title: string;
    description: string;
    category: Course['category'];
    difficulty_level: Course['difficulty_level'];
    estimated_duration: number;
    thumbnail: string;
  }>({
    title: '',
    description: '',
    category: 'web_dev',
    difficulty_level: 'beginner',
    estimated_duration: 60,
    thumbnail: '',
  });

  const pollIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    return () => {
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
        pollIntervalRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    fetchCourses();
  }, []);

  // Expand all groups by default when courses change
  useEffect(() => {
    if (courses.length > 0) {
      const allGroups = new Set<string>();
      courses.forEach(course => {
        if (course.is_sub_topic && course.parent_topic_name) {
          allGroups.add(course.parent_topic_name);
        } else if (!course.is_sub_topic && !course.parent_topic_name) {
          allGroups.add(`__broad__${course.title}`);
        } else {
          allGroups.add(`__standalone__${course.id}`);
        }
      });
      setExpandedGroups(allGroups);
    }
  }, [courses]);

  const fetchCourses = async () => {
    try {
      setLoading(true);
      const response = await courseAPI.list({ is_popular: true, page_size: 100 });
      setCourses(response.results || []);
      setError(null);
    } catch (err: any) {
      setError(err.message || 'Failed to load courses');
      console.error('Error fetching courses:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleCreateCourse = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setCreating(true);
      setPlanningStatus('Analyzing topic and creating course plan...');

      // Create course planning task
      const planningTask = await coursePlanningAPI.create({
        course_title: formData.title,
        course_description: formData.description,
        category: formData.category,
        difficulty_level: formData.difficulty_level,
        estimated_duration: formData.estimated_duration,
        thumbnail: formData.thumbnail,
      });

      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
      }
      // Poll for task completion
      pollIntervalRef.current = setInterval(async () => {
        try {
          const status = await coursePlanningAPI.getStatus(planningTask.id);
          setPlanningStatus(status.progress_message || 'Processing...');

          if (status.status === 'completed') {
            if (pollIntervalRef.current) {
              clearInterval(pollIntervalRef.current);
              pollIntervalRef.current = null;
            }
            setCreating(false);
            setPlanningStatus('');

            // Show success message
            const coursesCreated = status.created_courses?.length || 0;
            const message = status.result_data?.is_broad
              ? `Successfully created ${coursesCreated} courses! The topic was broad and has been split into a structured learning path.`
              : 'Successfully created course!';
            alert(message);

            // Close dialog and refresh courses
            setDialogOpen(false);
            setFormData({
              title: '',
              description: '',
              category: 'web_dev',
              difficulty_level: 'beginner',
              estimated_duration: 60,
              thumbnail: '',
            });
            fetchCourses();
          } else if (status.status === 'failed') {
            if (pollIntervalRef.current) {
              clearInterval(pollIntervalRef.current);
              pollIntervalRef.current = null;
            }
            setCreating(false);
            setPlanningStatus('');
            alert('Failed to create course: ' + (status.error_message || 'Unknown error'));
          }
        } catch {
          if (pollIntervalRef.current) {
            clearInterval(pollIntervalRef.current);
            pollIntervalRef.current = null;
          }
          setCreating(false);
          setPlanningStatus('');
          alert('Failed to check course planning status');
        }
      }, 2000); // Poll every 2 seconds

    } catch (err: any) {
      setCreating(false);
      setPlanningStatus('');
      alert('Failed to create course: ' + (err.message || 'Unknown error'));
    }
  };

  const handleEnrollClick = (e: React.MouseEvent, course: Course) => {
    e.stopPropagation();
    if (!isAuthenticated) {
      navigate('/login');
      return;
    }
    // Broad parent topic (is_sub_topic=false, no parent) — cannot enroll directly
    if (course.is_sub_topic === false && !course.parent_topic_name) {
      alert(`Please choose a learnable sub-topic for "${course.title}" from the course details page.`);
      navigate(`/courses/${course.id}`);
      return;
    }
    setSelectedCourse(course);
    setAssessmentDialogOpen(true);
  };

  const handleEnrollmentComplete = (enrollmentId: number) => {
    navigate(`/course/${enrollmentId}`);
  };

  const filteredCourses = courses.filter((course) => {
    const matchesSearch = course.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      course.description.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesCategory = categoryFilter === 'all' || course.category === categoryFilter;
    return matchesSearch && matchesCategory;
  });

  // Collect names of parent topics that have sub-topics in the current filtered list
  const parentNamesWithChildren = new Set(
    filteredCourses
      .filter(c => c.is_sub_topic && c.parent_topic_name)
      .map(c => c.parent_topic_name as string)
  );

  // Group courses by parent topic
  const groupedCourses = filteredCourses.reduce((groups, course) => {
    if (course.is_sub_topic && course.parent_topic_name) {
      // Sub-topic: group it under its parent topic name
      if (!groups[course.parent_topic_name]) {
        groups[course.parent_topic_name] = [];
      }
      groups[course.parent_topic_name].push(course);
    } else if (!course.is_sub_topic && !course.parent_topic_name) {
      // Broad parent topic (is_sub_topic=false, no parent)
      // Only show as a card if its sub-topics are NOT already shown as a group
      // (prevents duplicating when sub-topics appear separately under the same name)
      if (!parentNamesWithChildren.has(course.title)) {
        const key = `__broad__${course.title}`;
        if (!groups[key]) groups[key] = [];
        groups[key].push(course);
      }
    } else {
      // Standalone narrow course (is_sub_topic=true, no parent_topic_name)
      const key = `__standalone__${course.id}`;
      groups[key] = [course];
    }
    return groups;
  }, {} as Record<string, Course[]>);

  const toggleGroup = (groupKey: string) => {
    const newExpanded = new Set(expandedGroups);
    if (newExpanded.has(groupKey)) {
      newExpanded.delete(groupKey);
    } else {
      newExpanded.add(groupKey);
    }
    setExpandedGroups(newExpanded);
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

  if (error) {
    return (
      <div className="app-shell">
        <Sidebar />
        <main className="app-main flex items-center justify-center">
          <div className="text-center">
            <p className="text-red-600 mb-4">{error}</p>
            <Button onClick={fetchCourses}>Retry</Button>
          </div>
        </main>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <Sidebar />

      <main className="app-main">
        <div className="p-8">
          {/* Header */}
          <div className="mb-8 flex items-center justify-between">
            <div>
              <h1 className="text-4xl font-semibold text-neutral-900 mb-2 flex items-center gap-2">
                <TrendingUp className="w-10 h-10 text-neutral-700" />
                Popular Courses
              </h1>
              <p className="text-neutral-600 text-lg">
                Discover the most popular courses across all categories
              </p>
            </div>

            {/* Create Course Button - Only for authenticated users */}
            {isAuthenticated && (
              <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
                <DialogTrigger asChild>
                  <Button className="bg-neutral-900 hover:bg-neutral-800 text-white">
                    <Plus className="w-5 h-5 mr-2" />
                    Create New Course
                  </Button>
                </DialogTrigger>
                <DialogContent className="sm:max-w-[600px]">
                  <form onSubmit={handleCreateCourse}>
                    <DialogHeader>
                      <DialogTitle>Create New Course</DialogTitle>
                      <DialogDescription>
                        Fill in the details below to create a new course.
                      </DialogDescription>
                    </DialogHeader>
                    <div className="grid gap-4 py-4">
                      <div className="grid gap-2">
                        <Label htmlFor="title">Course Title *</Label>
                        <Input
                          id="title"
                          value={formData.title}
                          onChange={(e) => setFormData({ ...formData, title: e.target.value })}
                          placeholder="e.g., Full-Stack Web Development"
                          required
                        />
                      </div>

                      <div className="grid gap-2">
                        <Label htmlFor="description">Description *</Label>
                        <textarea
                          id="description"
                          className="flex min-h-[120px] w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm placeholder:text-gray-400 focus:outline-none focus:ring-2 focus:ring-neutral-900/20 disabled:cursor-not-allowed disabled:opacity-50"
                          value={formData.description}
                          onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                          placeholder="Describe what students will learn..."
                          required
                        />
                      </div>

                      <div className="grid grid-cols-2 gap-4">
                        <div className="grid gap-2">
                          <Label htmlFor="category">Category *</Label>
                          <Select
                            value={formData.category}
                            onValueChange={(value) => setFormData({ ...formData, category: value as Course['category'] })}
                          >
                            <SelectTrigger>
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                              {Object.entries(CATEGORY_LABELS).map(([value, label]) => (
                                <SelectItem key={value} value={value}>
                                  {label}
                                </SelectItem>
                              ))}
                            </SelectContent>
                          </Select>
                        </div>

                        <div className="grid gap-2">
                          <Label htmlFor="difficulty">Difficulty Level *</Label>
                          <Select
                            value={formData.difficulty_level}
                            onValueChange={(value) => setFormData({ ...formData, difficulty_level: value as Course['difficulty_level'] })}
                          >
                            <SelectTrigger>
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                              <SelectItem value="beginner">Beginner</SelectItem>
                              <SelectItem value="intermediate">Intermediate</SelectItem>
                              <SelectItem value="advanced">Advanced</SelectItem>
                            </SelectContent>
                          </Select>
                        </div>
                      </div>

                      <div className="grid gap-2">
                        <Label htmlFor="duration">Estimated Duration (minutes) *</Label>
                        <Input
                          id="duration"
                          type="number"
                          min="30"
                          value={formData.estimated_duration}
                          onChange={(e) => setFormData({ ...formData, estimated_duration: parseInt(e.target.value) || 60 })}
                          required
                        />
                      </div>

                      <div className="grid gap-2">
                        <Label htmlFor="thumbnail">Thumbnail URL (optional)</Label>
                        <Input
                          id="thumbnail"
                          type="url"
                          value={formData.thumbnail}
                          onChange={(e) => setFormData({ ...formData, thumbnail: e.target.value })}
                          placeholder="https://example.com/image.jpg"
                        />
                      </div>
                    </div>

                    {/* Show planning status when creating */}
                    {creating && planningStatus && (
                      <div className="flex items-center gap-2 text-sm text-neutral-700 bg-neutral-100 p-3 rounded-md">
                        <Loader2 className="w-4 h-4 animate-spin" />
                        <span>{planningStatus}</span>
                      </div>
                    )}

                    <DialogFooter>
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => setDialogOpen(false)}
                        disabled={creating}
                      >
                        Cancel
                      </Button>
                      <Button type="submit" disabled={creating}>
                        {creating ? (
                          <>
                            <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                            Planning Course...
                          </>
                        ) : (
                          'Create Course'
                        )}
                      </Button>
                    </DialogFooter>
                  </form>
                </DialogContent>
              </Dialog>
            )}
          </div>

          {/* Filters */}
          <div className="mb-6 flex flex-col sm:flex-row gap-3 sm:gap-4">
            <div className="flex-1 relative min-w-0">
              <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 w-5 h-5 text-gray-400" />
              <Input
                type="text"
                placeholder="Search courses..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="pl-10"
              />
            </div>

            <Select value={categoryFilter} onValueChange={setCategoryFilter}>
              <SelectTrigger className="w-full sm:w-[240px]">
                <Filter className="w-4 h-4 mr-2" />
                <SelectValue placeholder="All Categories" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Categories</SelectItem>
                {Object.entries(CATEGORY_LABELS).map(([value, label]) => (
                  <SelectItem key={value} value={value}>
                    {label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {/* Stats */}
          <div className="mb-6 flex items-center justify-between">
            <div className="text-neutral-600">
              Showing {filteredCourses.length} course{filteredCourses.length !== 1 ? 's' : ''} in {Object.keys(groupedCourses).length} group{Object.keys(groupedCourses).length !== 1 ? 's' : ''}
            </div>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  const allGroups = new Set<string>();
                  courses.forEach(course => {
                    if (course.is_sub_topic && course.parent_topic_name) {
                      allGroups.add(course.parent_topic_name);
                    } else if (!course.is_sub_topic && !course.parent_topic_name) {
                      allGroups.add(`__broad__${course.title}`);
                    } else {
                      allGroups.add(`__standalone__${course.id}`);
                    }
                  });
                  setExpandedGroups(allGroups);
                }}
              >
                Expand All
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setExpandedGroups(new Set())}
              >
                Collapse All
              </Button>
            </div>
          </div>

          {/* Courses Grid */}
          {Object.keys(groupedCourses).length === 0 ? (
            <div className="text-center py-12">
              <BookOpen className="w-16 h-16 text-gray-400 mx-auto mb-4" />
              <h3 className="text-xl font-semibold text-neutral-900 mb-2">No courses found</h3>
              <p className="text-neutral-600">
                {searchQuery || categoryFilter !== 'all'
                  ? 'Try adjusting your filters'
                  : 'Be the first to create a course!'}
              </p>
            </div>
          ) : (
            <div className="space-y-6">
              {Object.entries(groupedCourses).map(([groupKey, groupCourses]) => {
                const isBroadTopic = groupKey.startsWith('__broad__');
                const isStandalone = groupKey.startsWith('__standalone__');
                const displayName = isBroadTopic
                  ? groupKey.replace('__broad__', '')
                  : isStandalone
                    ? groupCourses[0]?.title ?? groupKey
                    : groupKey;
                const isExpanded = expandedGroups.has(groupKey);

                return (
                  <div key={groupKey} className="bg-white rounded-lg shadow-sm border border-neutral-200">
                    {/* Group Header */}
                    <div
                      className="flex items-center justify-between p-4 cursor-pointer hover:bg-neutral-50 transition-colors"
                      onClick={() => toggleGroup(groupKey)}
                    >
                      <div className="flex items-center gap-3">
                        {isExpanded ? (
                          <ChevronDown className="w-5 h-5 text-neutral-600" />
                        ) : (
                          <ChevronRight className="w-5 h-5 text-neutral-600" />
                        )}
                        <h2 className="text-xl font-semibold text-neutral-900">{displayName}</h2>
                        <Badge variant="secondary" className="ml-2">
                          {groupCourses.length} {groupCourses.length === 1 ? 'course' : 'courses'}
                        </Badge>
                      </div>
                    </div>

                    {/* Group Courses */}
                    {isExpanded && (
                      <div className="p-4 pt-0">
                        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                          {groupCourses.map((course) => (
                            <Card
                              key={course.id}
                              className="hover:shadow-xl transition-shadow cursor-pointer"
                              onClick={() => navigate(`/courses/${course.id}`)}
                            >
                              {/* Thumbnail */}
                              {course.thumbnail && (
                                <div className="w-full h-48 overflow-hidden rounded-t-lg">
                                  <img
                                    src={course.thumbnail}
                                    alt={course.title}
                                    className="w-full h-full object-cover"
                                    onError={(e) => {
                                      e.currentTarget.style.display = 'none';
                                    }}
                                  />
                                </div>
                              )}

                              <CardHeader>
                                <div className="flex items-start justify-between gap-2 mb-2">
                                  <Badge variant="secondary" className="text-xs">
                                    {CATEGORY_LABELS[course.category] || course.category}
                                  </Badge>
                                  <Badge className={`text-xs ${DIFFICULTY_COLORS[course.difficulty_level]}`}>
                                    {course.difficulty_level}
                                  </Badge>
                                </div>
                                <CardTitle className="text-xl line-clamp-2">
                                  {course.title}
                                </CardTitle>
                              </CardHeader>

                              <CardContent>
                                <CardDescription className="line-clamp-3 mb-4">
                                  {course.description}
                                </CardDescription>

                                <div className="flex flex-wrap items-center gap-4 text-sm text-neutral-600">
                                  <div className="flex items-center gap-1">
                                    <Clock className="w-4 h-4" />
                                    <span>{course.estimated_duration} min</span>
                                  </div>
                                  <div className="flex items-center gap-1">
                                    <BookOpen className="w-4 h-4" />
                                    <span>
                                      {course.modules_count && course.modules_count > 0
                                        ? `${course.modules_count} ${course.modules_count === 1 ? 'module' : 'modules'}`
                                        : 'Personalized syllabus'}
                                    </span>
                                  </div>
                                </div>
                              </CardContent>

                              <CardFooter className="flex gap-2">
                                {isAuthenticated ? (
                                  <>
                                    <Button
                                      className="flex-1 bg-neutral-900 hover:bg-neutral-800 text-white"
                                      onClick={(e) => handleEnrollClick(e, course)}
                                      disabled={course.is_sub_topic === false && !course.parent_topic_name}
                                    >
                                      <GraduationCap className="w-4 h-4 mr-2" />
                                      {course.is_sub_topic === false && !course.parent_topic_name ? 'Choose Sub-topic' : 'Enroll Now'}
                                    </Button>
                                    <Button
                                      variant="outline"
                                      className="flex-1"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        navigate(`/courses/${course.id}`);
                                      }}
                                    >
                                      View Details
                                    </Button>
                                  </>
                                ) : (
                                  <Button
                                    className="w-full"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      navigate('/login');
                                    }}
                                  >
                                    Login to Enroll
                                  </Button>
                                )}
                              </CardFooter>
                            </Card>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </main>

      {/* Assessment Dialog */}
      {selectedCourse && (
        <AssessmentDialog
          open={assessmentDialogOpen}
          onOpenChange={setAssessmentDialogOpen}
          courseId={selectedCourse.id}
          courseName={selectedCourse.title}
          onEnrollmentComplete={handleEnrollmentComplete}
        />
      )}
    </div>
  );
}
