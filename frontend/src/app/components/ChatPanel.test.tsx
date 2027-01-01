import { beforeEach, describe, expect, test, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ChatPanel } from './ChatPanel';

const sendMessageMock = vi.fn();
const getChatHistoryMock = vi.fn();
const clearChatHistoryMock = vi.fn();

vi.mock('../../services/api', () => ({
  chatAPI: {
    sendMessage: (...args: any[]) => sendMessageMock(...args),
    getChatHistory: (...args: any[]) => getChatHistoryMock(...args),
    clearChatHistory: (...args: any[]) => clearChatHistoryMock(...args),
  },
}));

describe('ChatPanel grounded RAG behavior', () => {
  beforeEach(() => {
    sendMessageMock.mockReset();
    getChatHistoryMock.mockReset();
    clearChatHistoryMock.mockReset();
    getChatHistoryMock.mockResolvedValue({ messages: [] });
    Element.prototype.scrollIntoView = vi.fn();
  });

  test('sends enrollment and lesson IDs without client-supplied context and renders citations', async () => {
    sendMessageMock.mockResolvedValue({
      response: 'Linear regression minimizes squared residuals [1].',
      grounded_in_material: true,
      citations: [
        {
          chunk_id: 10,
          lesson_id: 5,
          topic_name: 'OLS Basics',
          chunk_index: 0,
          score: 0.91,
          snippet: 'Ordinary least squares minimizes residual sum of squares.',
        },
      ],
    });

    render(
      <ChatPanel
        topicName="OLS Basics"
        courseName="ML 101"
        hasContent={true}
        enrollmentId={7}
        lessonId={5}
      />
    );

    const textarea = await screen.findByPlaceholderText(/ask about this topic/i);
    fireEvent.change(textarea, { target: { value: 'How does OLS work?' } });
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: false });

    await waitFor(() => {
      expect(sendMessageMock).toHaveBeenCalledTimes(1);
    });
    const sentPayload = sendMessageMock.mock.calls[0][0];
    expect(sentPayload).toEqual({
      message: 'How does OLS work?',
      enrollment_id: 7,
      lesson_id: 5,
      topic_name: 'OLS Basics',
      tutor_mode: 'explain',
      difficulty_override: 'auto',
    });
    expect('context' in sentPayload).toBe(false);

    expect(await screen.findByText(/minimizes squared residuals/i)).toBeInTheDocument();
    expect(screen.getByText('[1]')).toBeInTheDocument();
    expect(screen.getByText('OLS Basics')).toBeInTheDocument();
    expect(screen.getByText('91%')).toBeInTheDocument();
  });
});
