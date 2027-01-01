import type { PodcastFormatMode } from '../../services/api';

export interface PodcastFormatOption {
  value: PodcastFormatMode;
  label: string;
  description: string;
}

export const PODCAST_FORMAT_OPTIONS: PodcastFormatOption[] = [
  {
    value: 'quick_concept',
    label: 'Quick Concept',
    description: 'Tight 2-minute overview covering the core intuition and one example.',
  },
  {
    value: 'detailed_discussion',
    label: 'Detailed Discussion',
    description: 'In-depth back-and-forth with derivations, trade-offs, and worked examples.',
  },
  {
    value: 'guided_revision',
    label: 'Guided Revision',
    description: 'Active-recall recap with rapid Q&A prompts for exam review.',
  },
  {
    value: 'misconception_focus',
    label: 'Misconception Focus',
    description: 'Targets common traps, wrong assumptions, and corrective reasoning.',
  },
];
