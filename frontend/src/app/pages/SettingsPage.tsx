import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router';
import { Sidebar } from '../components/Sidebar';
import { User, Bell, Lock, Headphones, CheckCircle2 } from 'lucide-react';
import { useAuth } from '../../hooks/useAuth';
import { authAPI, userAPI } from '../../services/api';

export default function SettingsPage() {
  const navigate = useNavigate();
  const { user, updateProfile, updatePreferences, handleLogout } = useAuth();

  const [fullName, setFullName] = useState(user?.full_name || '');
  const [bio, setBio] = useState(user?.bio || '');
  const [notifyEmail, setNotifyEmail] = useState(user?.notify_email ?? true);
  const [notifyPush, setNotifyPush] = useState(user?.notify_push ?? true);
  const [notifyCourseUpdates, setNotifyCourseUpdates] = useState(user?.notify_course_updates ?? false);
  const [podcastEnabled, setPodcastEnabled] = useState(user?.learning_profile?.podcast_enabled ?? true);
  const [podcastAutoGenerate, setPodcastAutoGenerate] = useState(user?.learning_profile?.podcast_auto_generate ?? false);
  const [statusMessage, setStatusMessage] = useState('');
  const [errorMessage, setErrorMessage] = useState('');
  const [saving, setSaving] = useState(false);

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [deletePassword, setDeletePassword] = useState('');

  useEffect(() => {
    if (user) {
      setFullName(user.full_name || '');
      setBio(user.bio || '');
      setNotifyEmail(user.notify_email ?? true);
      setNotifyPush(user.notify_push ?? true);
      setNotifyCourseUpdates(user.notify_course_updates ?? false);
      if (user.learning_profile) {
        setPodcastEnabled(user.learning_profile.podcast_enabled);
        setPodcastAutoGenerate(user.learning_profile.podcast_auto_generate);
      }
    }
  }, [user]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setStatusMessage('');
    setErrorMessage('');
    const res = await updateProfile({
      full_name: fullName,
      bio,
      notify_email: notifyEmail,
      notify_push: notifyPush,
      notify_course_updates: notifyCourseUpdates,
    });
    const prefRes = await updatePreferences({
      podcast_enabled: podcastEnabled,
      podcast_auto_generate: podcastAutoGenerate,
    });
    setSaving(false);
    if (res.meta.requestStatus === 'fulfilled' && prefRes.meta.requestStatus === 'fulfilled') {
      setStatusMessage('Settings saved.');
    } else {
      setErrorMessage('Failed to save settings.');
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatusMessage('');
    setErrorMessage('');
    if (newPassword !== confirmPassword) {
      setErrorMessage('New passwords do not match.');
      return;
    }
    try {
      await authAPI.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setStatusMessage('Password updated successfully.');
    } catch (err: any) {
      setErrorMessage(err?.response?.data?.error || 'Could not change password.');
    }
  };

  const handleDeleteAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage('');
    if (!deletePassword) {
      setErrorMessage('Enter your current password to confirm account deletion.');
      return;
    }
    try {
      await userAPI.deleteAccount(deletePassword);
      await handleLogout();
      navigate('/login', { replace: true });
    } catch (err: any) {
      setErrorMessage(err?.response?.data?.error || 'Failed to delete account.');
    }
  };

  const initials = (fullName || user?.email || 'U')
    .split(/\s+/)
    .map((p) => p[0]?.toUpperCase() || '')
    .join('')
    .slice(0, 2);

  return (
    <div className="app-shell">
      <Sidebar />
      <main className="app-main">
        <div className="app-content">
          <div className="mb-8">
            <p className="text-xs uppercase tracking-[0.14em] text-neutral-500 mb-2">Preferences Center</p>
            <h1 className="text-4xl font-semibold text-neutral-900 mb-2">Settings</h1>
            <p className="text-neutral-600 text-lg">Manage your account and preferences</p>
          </div>

          {statusMessage && (
            <div className="mb-6 flex items-center gap-2 rounded-xl border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-800">
              <CheckCircle2 className="w-4 h-4" />
              {statusMessage}
            </div>
          )}
          {errorMessage && (
            <div role="alert" className="mb-6 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
              {errorMessage}
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
            <div className="lg:col-span-1">
              <div className="surface-card p-4 sticky top-8 space-y-1">
                <a href="#profile" className="flex items-center gap-3 px-4 py-3 rounded-xl bg-neutral-900 text-white font-medium">
                  <User className="w-5 h-5" /> Profile
                </a>
                <a href="#notifications" className="flex items-center gap-3 px-4 py-3 rounded-xl text-neutral-600 hover:bg-neutral-100 font-medium">
                  <Bell className="w-5 h-5" /> Notifications
                </a>
                <a href="#security" className="flex items-center gap-3 px-4 py-3 rounded-xl text-neutral-600 hover:bg-neutral-100 font-medium">
                  <Lock className="w-5 h-5" /> Security
                </a>
              </div>
            </div>

            <div className="lg:col-span-2 space-y-8">
              <form onSubmit={handleSaveProfile} className="space-y-8">
                <section id="profile" className="surface-card p-8 space-y-6">
                  <div className="flex items-center gap-4">
                    <User className="w-6 h-6 text-neutral-900" />
                    <h2 className="text-2xl font-semibold text-neutral-900">Profile Settings</h2>
                  </div>
                  <div className="flex items-center gap-4">
                    <div className="w-16 h-16 bg-neutral-900 rounded-full flex items-center justify-center text-white text-xl font-semibold">
                      {initials}
                    </div>
                    <div>
                      <p className="font-medium text-neutral-900">{user?.email || 'Not signed in'}</p>
                      <p className="text-xs text-neutral-500">Account email cannot be changed here.</p>
                    </div>
                  </div>
                  <div>
                    <label htmlFor="full-name" className="block text-sm font-medium text-neutral-700 mb-2">Full Name</label>
                    <input
                      id="full-name"
                      type="text"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      className="w-full px-4 py-3 rounded-xl border border-neutral-300"
                    />
                  </div>
                  <div>
                    <label htmlFor="bio" className="block text-sm font-medium text-neutral-700 mb-2">Bio</label>
                    <textarea
                      id="bio"
                      rows={3}
                      value={bio}
                      onChange={(e) => setBio(e.target.value)}
                      className="w-full px-4 py-3 rounded-xl border border-neutral-300"
                    />
                  </div>
                </section>

                <section id="notifications" className="surface-card p-8 space-y-4">
                  <div className="flex items-center gap-4 mb-2">
                    <Bell className="w-6 h-6 text-neutral-900" />
                    <h2 className="text-2xl font-semibold text-neutral-900">Notifications & Audio</h2>
                  </div>
                  <label className="flex items-center justify-between py-2">
                    <span>Email Notifications</span>
                    <input type="checkbox" checked={notifyEmail} onChange={(e) => setNotifyEmail(e.target.checked)} />
                  </label>
                  <label className="flex items-center justify-between py-2">
                    <span>Push Notifications</span>
                    <input type="checkbox" checked={notifyPush} onChange={(e) => setNotifyPush(e.target.checked)} />
                  </label>
                  <label className="flex items-center justify-between py-2">
                    <span>Course Updates</span>
                    <input type="checkbox" checked={notifyCourseUpdates} onChange={(e) => setNotifyCourseUpdates(e.target.checked)} />
                  </label>
                  <div className="flex items-center gap-2 pt-2 text-neutral-900 font-medium">
                    <Headphones className="w-4 h-4" /> Podcast Preferences
                  </div>
                  <label className="flex items-center justify-between py-1">
                    <span>Enable Audio Podcasts</span>
                    <input type="checkbox" checked={podcastEnabled} onChange={(e) => setPodcastEnabled(e.target.checked)} />
                  </label>
                  <label className="flex items-center justify-between py-1">
                    <span>Auto-Generate Podcasts</span>
                    <input
                      type="checkbox"
                      disabled={!podcastEnabled}
                      checked={podcastAutoGenerate}
                      onChange={(e) => setPodcastAutoGenerate(e.target.checked)}
                    />
                  </label>
                  <button
                    type="submit"
                    disabled={saving}
                    className="w-full py-3 bg-neutral-900 text-white rounded-xl font-medium hover:bg-neutral-800 disabled:opacity-50"
                  >
                    {saving ? 'Saving...' : 'Save Changes'}
                  </button>
                </section>
              </form>

              <section id="security" className="surface-card p-8 space-y-4">
                <div className="flex items-center gap-4">
                  <Lock className="w-6 h-6 text-neutral-900" />
                  <h2 className="text-2xl font-semibold text-neutral-900">Change Password</h2>
                </div>
                <form onSubmit={handleChangePassword} className="space-y-4">
                  <input
                    type="password"
                    required
                    placeholder="Current password"
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                    className="w-full px-4 py-3 rounded-xl border border-neutral-300"
                  />
                  <input
                    type="password"
                    required
                    minLength={8}
                    placeholder="New password (min 8 chars)"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    className="w-full px-4 py-3 rounded-xl border border-neutral-300"
                  />
                  <input
                    type="password"
                    required
                    minLength={8}
                    placeholder="Confirm new password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    className="w-full px-4 py-3 rounded-xl border border-neutral-300"
                  />
                  <button type="submit" className="w-full py-3 bg-neutral-900 text-white rounded-xl font-medium hover:bg-neutral-800">
                    Update Password
                  </button>
                </form>
              </section>

              <section className="bg-red-50 border border-red-200 rounded-2xl p-8 space-y-4">
                <h3 className="text-xl font-semibold text-red-900">Danger Zone</h3>
                <p className="text-red-700 text-sm">Deleting your account is permanent and removes all progress and enrollments.</p>
                <form onSubmit={handleDeleteAccount} className="flex flex-col sm:flex-row gap-3">
                  <input
                    type="password"
                    placeholder="Confirm with current password"
                    value={deletePassword}
                    onChange={(e) => setDeletePassword(e.target.value)}
                    className="flex-1 px-4 py-3 rounded-xl border border-red-300 bg-white"
                  />
                  <button type="submit" className="px-6 py-3 bg-red-600 text-white rounded-xl font-medium hover:bg-red-700">
                    Delete Account
                  </button>
                </form>
              </section>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
