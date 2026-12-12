import { useEffect, useState } from "react";
import { StoryInfo, listStories } from "./api";
import { savedSession } from "./sessions";

interface MenuProps {
  onPlay: (storyId: string) => void;
}

// Ana menü: hikâye kartları. Yarım kalmış bir oyun varsa kart "Devam et" der.
export default function Menu({ onPlay }: MenuProps) {
  const [stories, setStories] = useState<StoryInfo[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listStories()
      .then(setStories)
      .catch((err) => setError(err instanceof Error ? err.message : "Bir hata oluştu."));
  }, []);

  return (
    <div className="menu">
      <header className="menu-header">
        <h1>LLM Dedektif</h1>
        <p>
          Şüphelileri serbestçe sorgulayın, ipuçlarını defterinize toplayın, katili gerekçesiyle suçlayın.
          Tek suçlama hakkınız var.
        </p>
      </header>

      {!stories && (
        <div className="status">
          <p>{error ?? "Dosyalar getiriliyor…"}</p>
          {!error && <small>Sunucu uyanıyorsa bu bir dakika kadar sürebilir.</small>}
        </div>
      )}

      {stories && (
        <ul className="story-list">
          {stories.map((story) => (
            <li key={story.id} className="story-card">
              <h2>{story.title}</h2>
              <p className="setting">{story.setting}</p>
              <p className="summary">{story.summary}</p>
              <ul className="tags">
                {story.tags.map((tag) => (
                  <li key={tag}>{tag}</li>
                ))}
              </ul>
              <button type="button" className="primary" onClick={() => onPlay(story.id)}>
                {savedSession(story.id) ? "Devam et" : "Başla"}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
