import { FormEvent, useEffect, useRef, useState } from "react";
import { AccuseDialog, VerdictScreen } from "./Accusation";
import { ApiError, GameState, accuse, createSession, getSession, sendChat } from "./api";
import { forgetSession, savedSession, saveSession } from "./sessions";

const MAX_CHARS = 500; // backend'deki max_message_chars ile aynı

// Bu hikâyede kayıtlı oyun varsa onu getirir; yoksa ya da sunucuda bulunamazsa yenisini açar.
async function loadGame(storyId: string): Promise<GameState> {
  const saved = savedSession(storyId);
  if (saved) {
    try {
      return await getSession(saved);
    } catch (err) {
      if (!(err instanceof ApiError && err.status === 404)) throw err;
      forgetSession(storyId);
    }
  }
  const game = await createSession(storyId);
  saveSession(storyId, game.session_id);
  return game;
}

interface GameProps {
  storyId: string;
  onMenu: () => void;
}

export default function Game({ storyId, onMenu }: GameProps) {
  const [game, setGame] = useState<GameState | null>(null);
  const [activeId, setActiveId] = useState("");
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showReport, setShowReport] = useState(true);
  const [freshIds, setFreshIds] = useState<string[]>([]); // son cevapta deftere düşenler
  const [showAccuse, setShowAccuse] = useState(false);
  const [showVerdict, setShowVerdict] = useState(true); // oyun bittiyse sonuç ekranı açık mı

  useEffect(() => {
    loadGame(storyId)
      .then((loaded) => {
        setGame(loaded);
        setActiveId(loaded.suspects[0].id);
        // Daha önce konuşulmuş bir oyunsa tutanağı tekrar açma.
        setShowReport(Object.values(loaded.messages).every((list) => list.length === 0));
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Bir hata oluştu."));
  }, [storyId]);

  const messages = game?.messages[activeId] ?? [];

  // Yeni mesaj gelince ya da şüpheli değişince listenin sonuna kaydır.
  const bottomRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, loading, activeId]);

  if (!game) {
    return (
      <div className="status">
        <p>{error ?? "Dosya açılıyor…"}</p>
        {/* Ücretsiz sunucu boşta kalınca uyur; ilk istek bir dakikayı bulabilir. */}
        {!error && <small>Sunucu uyanıyorsa bu bir dakika kadar sürebilir.</small>}
        {error && (
          <button type="button" onClick={onMenu}>
            Ana menüye dön
          </button>
        )}
      </div>
    );
  }

  const suspect = game.suspects.find((s) => s.id === activeId) ?? game.suspects[0];
  const finished = game.verdict !== null; // suçlama yapıldıysa artık soru sorulamaz
  const outOfQuestions = game.remaining_questions <= 0;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const text = input.trim();
    if (!game || !text || loading) return;

    // Oyuncunun mesajını cevabı beklemeden ekrana koy.
    const before = game;
    const asked = [...messages, { role: "user" as const, content: text }];
    setGame({ ...before, messages: { ...before.messages, [suspect.id]: asked } });
    setInput("");
    setError(null);
    setLoading(true);

    try {
      const result = await sendChat(before.session_id, suspect.id, text);
      setGame({
        ...before,
        messages: {
          ...before.messages,
          [suspect.id]: [...asked, { role: "assistant", content: result.reply }],
        },
        notebook: [...before.notebook, ...result.new_clues],
        remaining_questions: result.remaining_questions,
      });
      setFreshIds(result.new_clues.map((clue) => clue.id));
    } catch (err) {
      // Cevap gelmediyse sunucu da soruyu kaydetmedi: ekranı eski hâline döndür.
      setGame(before);
      setInput(text);
      setError(err instanceof Error ? err.message : "Bir hata oluştu.");
    } finally {
      setLoading(false);
    }
  }

  async function handleAccuse(suspectId: string, reasoning: string) {
    if (!game) return;
    const verdict = await accuse(game.session_id, suspectId, reasoning);
    setGame({ ...game, verdict });
    setShowAccuse(false);
    setShowVerdict(true);
  }

  async function handleNewGame() {
    // Biten oyunda kaybedilecek bir şey yok; yalnızca süren oyunda onay iste.
    if (!finished && !window.confirm("Yeni oyun başlasın mı? Bu oyundaki konuşmalar ve defter silinir.")) return;
    try {
      const fresh = await createSession(storyId);
      saveSession(storyId, fresh.session_id);
      setGame(fresh);
      setActiveId(fresh.suspects[0].id);
      setFreshIds([]);
      setError(null);
      setShowReport(true);
      setShowAccuse(false);
      setShowVerdict(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bir hata oluştu.");
    }
  }

  return (
    <div className="page">
      <header className="header">
        <div>
          <h1>{game.story.title}</h1>
          <p>{game.story.setting}</p>
        </div>
        <div className="header-actions">
          <button type="button" onClick={onMenu} disabled={loading}>
            Ana menü
          </button>
          <button type="button" onClick={() => setShowReport(true)}>
            Tutanak
          </button>
          <button type="button" onClick={handleNewGame} disabled={loading}>
            Yeni oyun
          </button>
          {finished ? (
            <button type="button" className="primary" onClick={() => setShowVerdict(true)}>
              Sonuç
            </button>
          ) : (
            <button type="button" className="primary" onClick={() => setShowAccuse(true)} disabled={loading}>
              Suçla
            </button>
          )}
        </div>
      </header>

      <div className="layout">
        <section className="room">
          <nav className="tabs" aria-label="Şüpheliler">
            {game.suspects.map((s) => (
              <button
                key={s.id}
                type="button"
                className={s.id === suspect.id ? "tab active" : "tab"}
                onClick={() => setActiveId(s.id)}
                disabled={loading}
              >
                <strong>{s.name}</strong>
                <span>{s.role}</span>
              </button>
            ))}
          </nav>

          <main className="chat">
            {messages.length === 0 && (
              <p className="empty">{suspect.name} karşınızda oturuyor. İlk sorunuzu sorun.</p>
            )}
            {messages.map((message, index) => (
              <div key={index} className={`bubble ${message.role}`}>
                <span className="who">{message.role === "user" ? "Dedektif" : suspect.name}</span>
                {message.content}
              </div>
            ))}
            {loading && <div className="bubble assistant typing">…</div>}
            <div ref={bottomRef} />
          </main>

          {error && <p className="error">{error}</p>}

          <form className="composer" onSubmit={handleSubmit}>
            <input
              value={input}
              onChange={(event) => setInput(event.target.value)}
              maxLength={MAX_CHARS}
              placeholder={
                finished
                  ? "Dosya kapandı."
                  : outOfQuestions
                    ? "Bugünlük soru hakkınız doldu."
                    : `${suspect.name} için sorunuz…`
              }
              aria-label="Sorunuz"
              disabled={loading || finished || outOfQuestions}
            />
            <button type="submit" disabled={loading || finished || outOfQuestions || !input.trim()}>
              Sor
            </button>
          </form>
          {!finished && (
            <p className={game.remaining_questions <= 5 ? "quota low" : "quota"}>
              Bugün kalan soru hakkı: {game.remaining_questions}
            </p>
          )}
        </section>

        <aside className="notebook">
          <h2>Dedektif Defteri</h2>
          <p className="count">{game.notebook.length} ipucu</p>
          <ul>
            {game.notebook.map((clue) => (
              <li key={clue.id} className={freshIds.includes(clue.id) ? "fresh" : undefined}>
                {clue.text}
                <span className="source">{clue.source}</span>
              </li>
            ))}
          </ul>
        </aside>
      </div>

      {showAccuse && !finished && (
        <AccuseDialog
          suspects={game.suspects}
          hint={game.story.accuse_hint}
          onSubmit={handleAccuse} onCancel={() => setShowAccuse(false)} />
      )}

      {game.verdict && showVerdict && (
        <VerdictScreen verdict={game.verdict} onClose={() => setShowVerdict(false)} onNewGame={handleNewGame} />
      )}

      {showReport && !finished && (
        <div className="overlay" onClick={() => setShowReport(false)}>
          <div className="report" role="dialog" aria-label="Olay yeri tutanağı" onClick={(e) => e.stopPropagation()}>
            <pre>{game.scene_report}</pre>
            <button type="button" onClick={() => setShowReport(false)}>
              Sorguya başla
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
