import { describe, expect, test, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { InteractiveGuidePanel } from './InteractiveGuidePanel';
import { MindMapViewer } from './MindMapViewer';

describe('InteractiveGuidePanel discriminated v2 blocks (PQA-11)', () => {
  test('renders worked example, concept check with instant feedback, hint reveal, and reflection', () => {
    render(
      <InteractiveGuidePanel
        title="Gradient Descent Guide"
        overview="Master iterative optimization."
        blocks={[
          {
            type: 'worked_example',
            prompt: 'Take one step from x=4 with lr=0.25.',
            problem: 'Minimize $f(x) = x^2$.',
            steps: ['Compute derivative $2x = 8$.', 'Update $x = 4 - 0.25(8) = 2$.'],
            takeaway: 'Move opposite the gradient.',
          },
          {
            type: 'concept_check',
            prompt: 'Check sign',
            question: 'Which direction reduces loss locally?',
            options: ['Along gradient', 'Opposite gradient', 'Zero vector', 'Random'],
            correct_answer_index: 1,
            explanation: 'Negative gradient points downhill.',
          },
          {
            type: 'hint_step',
            prompt: 'Challenge',
            challenge: 'What if lr is too large?',
            hints: ['Check step magnitude.', 'Think about overshoot.'],
            solution_summary: 'The iterate can diverge.',
          },
          {
            type: 'reflection',
            prompt: 'Connect to practice',
            guiding_questions: ['How do you pick lr?', 'What symptoms show divergence?'],
            rubric_hints: 'Mention oscillation.',
          },
        ]}
      />
    );

    expect(screen.getByText('Worked Example')).toBeInTheDocument();
    expect(screen.getByText('Move opposite the gradient.', { exact: false })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Opposite gradient/i }));
    expect(screen.getByText(/Negative gradient points downhill/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Reveal Hint 1\/2/i }));
    expect(screen.getByText(/Check step magnitude/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Show Solution/i }));
    expect(screen.getByText(/can diverge/i)).toBeInTheDocument();
  });
});

describe('MindMapViewer editorial redesign with mastery & Ask Tutor (PQA-18)', () => {
  test('uses scoped ports, shows mastery badges, and invokes Ask Tutor callback', () => {
    const onAskTutor = vi.fn();
    render(
      <MindMapViewer
        data={{
          title: 'Linear Regression',
          level: 'Course Map',
          branches: [
            { name: 'Mean Squared Error Loss', subtopics: ['Residual squaring', 'Sensitivity to outliers'] },
          ],
        }}
        conceptNodes={[
          {
            id: 1,
            slug: 'ai_ml-mse',
            title: 'Mean Squared Error Loss',
            description: 'MSE',
            domain: 'ai_ml',
            difficulty: 'beginner',
            learning_objective: 'Compute MSE',
            lesson_id: 9,
            prerequisite_ids: [],
            mastery: {
              state: 'mastered',
              mastery_score: 92,
              confidence: 0.85,
              evidence_count: 4,
              contradiction_flag: false,
              next_review_at: null,
              explanation_summary: 'Solid.',
            },
          },
        ]}
        onAskTutor={onAskTutor}
      />
    );

    expect(screen.getByText('Mean Squared Error Loss')).toBeInTheDocument();
    expect(screen.getAllByText('Mastered').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/92%/i)).toBeInTheDocument();
    expect(document.getElementById('port-root-out')).toBeNull(); // No global DOM IDs!

    fireEvent.click(screen.getByRole('button', { name: /^Ask Tutor$/i }));
    expect(onAskTutor).toHaveBeenCalledWith('Mean Squared Error Loss');
  });
});
