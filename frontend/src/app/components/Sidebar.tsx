import { useEffect, useState } from 'react';
import { Home, BookOpen, TrendingUp, Layers, Settings, LogOut, User, Star, Shield, Menu, X } from 'lucide-react';
import { Link, useLocation, useNavigate } from 'react-router';
import { useAuth } from '../../hooks/useAuth';

export function Sidebar() {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, handleLogout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const menuItems = [
    { icon: Home, label: 'Dashboard', path: '/dashboard' },
    { icon: BookOpen, label: 'My Courses', path: '/my-courses' },
    { icon: Star, label: 'Popular Courses', path: '/courses/popular' },
    { icon: TrendingUp, label: 'Progress', path: '/progress' },
    { icon: Layers, label: 'Modules', path: '/modules' },
    { icon: Settings, label: 'Settings', path: '/settings' },
  ];

  const isStaff = user?.is_staff === true;

  // Close mobile drawer automatically on route change or Escape key
  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMobileOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [mobileOpen]);

  const onLogout = async () => {
    setMobileOpen(false);
    await handleLogout();
    navigate('/login');
  };

  const navContent = (
    <>
      <div className="flex items-center justify-between px-6 py-6 border-b border-neutral-200/80">
        <Link to="/dashboard" className="flex items-center gap-3 min-w-0">
          <div className="w-10 h-10 shrink-0 rounded-full bg-neutral-900 text-white flex items-center justify-center">
            <BookOpen className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <span className="font-semibold tracking-tight text-lg text-neutral-900 leading-none block">LearnPath</span>
            <p className="text-[11px] uppercase tracking-[0.16em] text-neutral-500 mt-1">AI Learning Studio</p>
          </div>
        </Link>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation menu"
          className="lg:hidden p-2 rounded-lg text-neutral-600 hover:bg-neutral-100"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {user && (
        <div className="px-6 py-4 border-b border-neutral-200/80">
          <div className="flex items-center gap-3">
            {user.avatar ? (
              <img src={user.avatar} alt={user.first_name} className="w-10 h-10 rounded-full shrink-0 object-cover" />
            ) : (
              <div className="w-10 h-10 shrink-0 bg-neutral-100 rounded-full flex items-center justify-center">
                <User className="w-5 h-5 text-neutral-600" />
              </div>
            )}
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-neutral-900 truncate">
                {user.first_name} {user.last_name}
              </p>
              <p className="text-xs text-neutral-500 truncate">{user.email}</p>
            </div>
          </div>
        </div>
      )}

      <nav className="flex-1 px-4 py-5 space-y-2 overflow-y-auto" aria-label="Main navigation">
        <h2 className="px-3 text-[11px] uppercase tracking-[0.14em] text-neutral-500 font-semibold">
          Quick Access
        </h2>
        {menuItems.map((item) => {
          const Icon = item.icon;
          const isActive = location.pathname === item.path ||
            (item.path === '/my-courses' && location.pathname.startsWith('/course/'));

          return (
            <Link
              key={item.path}
              to={item.path}
              className={`flex items-center gap-3 px-3 py-2.5 rounded-lg transition-all ${isActive
                ? 'bg-neutral-900 text-white shadow-sm'
                : 'text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900'
              }`}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span className="text-sm">{item.label}</span>
            </Link>
          );
        })}

        {isStaff && (
          <>
            <h2 className="px-3 text-[11px] uppercase tracking-[0.14em] text-neutral-500 font-semibold mt-4">
              Admin
            </h2>
            <Link
              to="/admin-dashboard"
              className={`flex items-center gap-3 px-3 py-2.5 rounded-lg transition-all ${
                location.pathname === '/admin-dashboard'
                  ? 'bg-indigo-600 text-white shadow-sm'
                  : 'text-indigo-600 hover:bg-indigo-50 hover:text-indigo-700'
              }`}
            >
              <Shield className="w-4 h-4 shrink-0" />
              <span className="text-sm font-medium">Admin Dashboard</span>
            </Link>
          </>
        )}
      </nav>

      <div className="p-4 border-t border-neutral-200/80">
        <button
          type="button"
          onClick={onLogout}
          className="flex items-center gap-3 px-3 py-2.5 rounded-lg text-rose-700 hover:bg-rose-50 transition-all w-full"
        >
          <LogOut className="w-4 h-4 shrink-0" />
          <span className="text-sm">Logout</span>
        </button>
      </div>
    </>
  );

  return (
    <>
      {/* Mobile / Tablet sticky header bar (< 1024px) */}
      <header className="lg:hidden fixed top-0 left-0 right-0 z-30 h-14 px-4 bg-white/95 backdrop-blur-sm border-b border-neutral-200 flex items-center justify-between">
        <button
          type="button"
          onClick={() => setMobileOpen(true)}
          aria-label="Open navigation menu"
          aria-expanded={mobileOpen}
          className="p-2 -ml-2 rounded-lg text-neutral-700 hover:bg-neutral-100"
        >
          <Menu className="w-5 h-5" />
        </button>
        <Link to="/dashboard" className="flex items-center gap-2 font-semibold text-neutral-900">
          <div className="w-7 h-7 rounded-full bg-neutral-900 text-white flex items-center justify-center">
            <BookOpen className="w-3.5 h-3.5" />
          </div>
          <span>LearnPath</span>
        </Link>
        <div className="w-9" aria-hidden="true" />
      </header>

      {/* Mobile slide-over backdrop */}
      {mobileOpen && (
        <div
          className="lg:hidden fixed inset-0 z-40 bg-black/40 backdrop-blur-[1px]"
          onClick={() => setMobileOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Mobile slide-over drawer */}
      <aside
        role={mobileOpen ? 'dialog' : undefined}
        aria-modal={mobileOpen ? true : undefined}
        aria-label={mobileOpen ? 'Navigation menu' : undefined}
        className={`lg:hidden fixed left-0 top-0 bottom-0 z-50 w-72 max-w-[85vw] bg-white border-r border-neutral-200 flex flex-col shadow-xl transition-transform duration-200 ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full pointer-events-none'
        }`}
        aria-hidden={!mobileOpen}
      >
        {navContent}
      </aside>

      {/* Desktop fixed rail (>= 1024px) */}
      <aside className="hidden lg:flex fixed left-0 top-0 h-screen w-72 border-r border-neutral-200 bg-white/90 backdrop-blur-sm flex-col z-20">
        {navContent}
      </aside>
    </>
  );
}
