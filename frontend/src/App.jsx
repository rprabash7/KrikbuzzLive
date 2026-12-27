
import { useState, useEffect, useRef } from "react";
import {
  Activity,
  Home,
  Trophy,
  CalendarDays,
  MessageCircle,
  Settings,
  Search,
  Bell,
  Radio,
  Users,
  Play,
  RefreshCw,
  Send,
  Wifi,
  WifiOff,
  Sparkles,
} from "lucide-react";
import "./App.css";

const API = "https://krikbuzz-live-backend-le79.onrender.com/api";
const WS = "wss://krikbuzz-live-backend-le79.onrender.com/ws";

function App() {
  const [activeTab, setActiveTab] = useState("Home");
  const [matches, setMatches] = useState([]);
  const [balls, setBalls] = useState([]);
  const [leaderboard, setLeaderboard] = useState([]);
  const [messages, setMessages] = useState([]);
  const [chatText, setChatText] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [socketConnected, setSocketConnected] = useState(false);

  const chatEndRef = useRef(null);
  const lastSeqRef = useRef(0);

  // Stores AI commentary if it arrives before its ball.
  const pendingCommentaryRef = useRef({});

  const token =
    localStorage.getItem("accessToken") ||
    localStorage.getItem("token");

  const menuItems = [
    { name: "Home", icon: Home },
    { name: "Live Scores", icon: Activity },
    { name: "Matches", icon: CalendarDays },
    { name: "Leaderboard", icon: Trophy },
    { name: "Community", icon: Users },
  ];

  const currentMatch =
    matches.find((match) => String(match.id) === "demo") ||
    matches[0];

  const matchId = currentMatch?.id;

  // Fetch matches from Django.
  const fetchMatches = async () => {
    try {
      const response = await fetch(`${API}/matches`);

      if (!response.ok) {
        throw new Error("Unable to fetch matches");
      }

      const data = await response.json();

      setMatches(Array.isArray(data) ? data : []);
      setError("");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  // Fetch previous ball history.
  const fetchBalls = async (id, since = 0) => {
    if (!id) return;

    try {
      const response = await fetch(
        `${API}/matches/${id}/balls?since=${since}`
      );

      if (!response.ok) {
        throw new Error("Unable to load ball history");
      }

      const data = await response.json();
      const incoming = data.balls || [];

      if (incoming.length === 0) return;

      setBalls((previous) => {
        const combined = [...previous];

        incoming.forEach((ball) => {
          const sequence = Number(ball.seq);

          const existingIndex = combined.findIndex(
            (item) => Number(item.seq) === sequence
          );

          const pending =
            pendingCommentaryRef.current[sequence];

          const updatedBall = pending
            ? {
                ...ball,
                commentary: pending,
                ai_commentary: true,
              }
            : ball;

          if (existingIndex >= 0) {
            combined[existingIndex] = {
              ...combined[existingIndex],
              ...updatedBall,
            };
          } else {
            combined.push(updatedBall);
          }

          if (pending) {
            delete pendingCommentaryRef.current[sequence];
          }
        });

        return combined
          .sort((a, b) => Number(a.seq) - Number(b.seq))
          .slice(-100);
      });

      lastSeqRef.current = Math.max(
        lastSeqRef.current,
        ...incoming.map((ball) => Number(ball.seq) || 0)
      );
    } catch (err) {
      console.error("Ball history:", err.message);
    }
  };

  // Receive live ball and update scoreboard.
  const handleLiveBall = (data) => {
    if (data.type !== "ball") return;

    const sequence = Number(data.seq);

    if (!sequence || sequence <= 0) return;

    lastSeqRef.current = Math.max(
      lastSeqRef.current,
      sequence
    );

    const pendingCommentary =
      pendingCommentaryRef.current[sequence];

    const updatedBall = pendingCommentary
      ? {
          ...data,
          commentary: pendingCommentary,
          ai_commentary: true,
        }
      : data;

    if (pendingCommentary) {
      delete pendingCommentaryRef.current[sequence];
    }

    setBalls((previous) => {
      const exists = previous.some(
        (ball) => Number(ball.seq) === sequence
      );

      if (exists) {
        return previous.map((ball) =>
          Number(ball.seq) === sequence
            ? {
                ...ball,
                ...updatedBall,
              }
            : ball
        );
      }

      return [...previous, updatedBall]
        .sort((a, b) => Number(a.seq) - Number(b.seq))
        .slice(-100);
    });

    // Update scoreboard immediately from WebSocket event.
    if (
      data.score !== undefined &&
      data.total_wickets !== undefined
    ) {
      setMatches((previous) =>
        previous.map((match) =>
          String(match.id) === String(matchId)
            ? {
                ...match,
                runs: data.score,
                wickets: data.total_wickets,
                overs: data.overs,
              }
            : match
        )
      );
    }
  };

  // Receive AI commentary from Ollama.
  const handleAICommentary = (data) => {
    if (
      data.type !== "commentary" ||
      !data.commentary ||
      data.seq === undefined
    ) {
      return;
    }

    const sequence = Number(data.seq);

    if (!sequence) return;

    console.log("OLLAMA AI COMMENTARY:", data);

    setBalls((previous) => {
      const exists = previous.some(
        (ball) => Number(ball.seq) === sequence
      );

      // Ball has not arrived yet. Save commentary temporarily.
      if (!exists) {
        pendingCommentaryRef.current[sequence] =
          data.commentary;

        return previous;
      }

      // Update the matching ball.
      return previous.map((ball) =>
        Number(ball.seq) === sequence
          ? {
              ...ball,
              commentary: data.commentary,
              ai_commentary: true,
            }
          : ball
      );
    });
  };

  // Fetch leaderboard.
  const fetchLeaderboard = async () => {
    if (!matchId) return;

    try {
      const response = await fetch(
        `${API}/matches/${matchId}/leaderboard`
      );

      if (!response.ok) {
        throw new Error("Leaderboard unavailable");
      }

      const data = await response.json();

      setLeaderboard(data.leaderboard || []);
    } catch (err) {
      console.error("Leaderboard:", err.message);
    }
  };

  // Fetch chat history.
  const fetchChatMessages = async () => {
    if (!matchId || !token) return;

    try {
      setChatLoading(true);
      setChatError("");

      const response = await fetch(
        `${API}/matches/${matchId}/chat`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      if (!response.ok) {
        throw new Error(
          response.status === 401
            ? "Please login again to use chat."
            : "Unable to load chat messages."
        );
      }

      const data = await response.json();

      setMessages(data.messages || []);
    } catch (err) {
      setChatError(err.message);
    } finally {
      setChatLoading(false);
    }
  };

  // Send chat message.
  const sendChatMessage = async (event) => {
    event.preventDefault();

    const text = chatText.trim();

    if (!text || !matchId || !token) return;

    try {
      setChatError("");

      const response = await fetch(
        `${API}/matches/${matchId}/chat`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({ text }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.error || "Unable to send message."
        );
      }

      setChatText("");

      if (data.chat) {
        setMessages((previous) => {
          const exists = previous.some(
            (item) => item.id === data.chat.id
          );

          return exists
            ? previous
            : [...previous, data.chat];
        });
      }
    } catch (err) {
      setChatError(err.message);
    }
  };

  // Load matches every 3 seconds.
  useEffect(() => {
    fetchMatches();

    const interval = setInterval(fetchMatches, 3000);

    return () => clearInterval(interval);
  }, []);

  // Load leaderboard.
  useEffect(() => {
    if (activeTab === "Leaderboard") {
      fetchLeaderboard();
    }
  }, [activeTab, matches]);

  // Live match WebSocket with reconnect and replay.
  useEffect(() => {
    if (activeTab !== "Live Scores" || !matchId) {
      setSocketConnected(false);
      return;
    }

    let socket;
    let reconnectTimer;
    let stopped = false;
    let reconnectDelay = 1000;

    lastSeqRef.current = 0;
    pendingCommentaryRef.current = {};
    setBalls([]);

    const connectSocket = async () => {
      // Load saved ball history before connecting.
      await fetchBalls(matchId, lastSeqRef.current);

      if (stopped) return;

      const socketUrl =
        `${WS}?matchId=${matchId}&since=${lastSeqRef.current}`;

      socket = new WebSocket(socketUrl);

      socket.onopen = () => {
        setSocketConnected(true);
        reconnectDelay = 1000;

        console.log("LIVE MATCH CONNECTED");
      };

      socket.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);

          if (data.type === "ball") {
            handleLiveBall(data);
          }

          if (data.type === "commentary") {
            handleAICommentary(data);
          }

          if (data.type === "connection") {
            console.log("WebSocket:", data.message);
          }
        } catch (err) {
          console.error("WebSocket message:", err);
        }
      };

      socket.onerror = () => {
        setSocketConnected(false);
        console.error("WebSocket connection error");
      };

      socket.onclose = () => {
        setSocketConnected(false);

        if (!stopped) {
          reconnectTimer = setTimeout(() => {
            connectSocket();
          }, reconnectDelay);

          reconnectDelay = Math.min(
            reconnectDelay * 2,
            10000
          );
        }
      };
    };

    connectSocket();

    return () => {
      stopped = true;
      clearTimeout(reconnectTimer);

      if (socket) {
        socket.close();
      }

      setSocketConnected(false);
    };
  }, [activeTab, matchId]);

  // Community chat WebSocket.
  useEffect(() => {
    if (
      activeTab !== "Community" ||
      !matchId ||
      !token
    ) {
      return;
    }

    fetchChatMessages();

    const socket = new WebSocket(
      `${WS}?matchId=${matchId}&since=0`
    );

    socket.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);

        if (data.type === "chat" && data.message) {
          setMessages((previous) => {
            const incoming = data.message;

            const exists = previous.some(
              (item) =>
                item.id && item.id === incoming.id
            );

            return exists
              ? previous
              : [...previous, incoming];
          });
        }
      } catch (err) {
        console.error("Chat WebSocket:", err);
      }
    };

    socket.onerror = () => {
      setChatError("Live chat connection failed.");
    };

    return () => socket.close();
  }, [activeTab, matchId, token]);

  // Auto-scroll chat.
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({
      behavior: "smooth",
    });
  }, [messages]);

  // Match card.
  const MatchCard = ({ match }) => (
    <div className="match-card">
      <div className="match-status">
        {match.status === "LIVE" && (
          <span className="live-dot"></span>
        )}
        {match.status}
      </div>

      <h3>
        {match.team_a} vs {match.team_b}
      </h3>

      <div className="score">
        {match.runs}/{match.wickets}
      </div>

      <p>
        Overs {match.overs} | {match.format}
      </p>

      <div className="match-footer">
        <span>{match.team_a} batting</span>
        <strong>{match.status}</strong>
      </div>
    </div>
  );

  // Live Scores screen.
  const renderLiveScores = () => (
    <section className="section">
      <div className="section-heading">
        <h2>
          <Radio size={20} /> Live Match Centre
        </h2>

        <button
          onClick={() =>
            fetchBalls(matchId, lastSeqRef.current)
          }
        >
          <RefreshCw size={16} /> Refresh
        </button>
      </div>

      {currentMatch && (
        <div className="match-card">
          <div className="match-status">
            <span className="live-dot"></span>
            LIVE MATCH
          </div>

          <h2>
            {currentMatch.team_a} vs {currentMatch.team_b}
          </h2>

          <div className="score">
            {currentMatch.runs}/{currentMatch.wickets}
          </div>

          <h3>
            Overs: {currentMatch.overs} | {currentMatch.format}
          </h3>

          <p>
            {socketConnected ? (
              <span style={{ color: "#35d47a" }}>
                <Wifi size={15} /> Live connection active
              </span>
            ) : (
              <span style={{ color: "#ffad42" }}>
                <WifiOff size={15} /> Connecting / reconnecting...
              </span>
            )}
          </p>
        </div>
      )}

      <h2 style={{ marginTop: "25px" }}>
        Ball-by-Ball Commentary
      </h2>

      {balls.length === 0 ? (
        <p>Waiting for live balls...</p>
      ) : (
        <div className="match-card">
          {[...balls].reverse().map((ball) => {
            const isWicket =
              ball.wicket === true ||
              Number(ball.wickets) > 0;

            return (
              <div
                key={ball.seq}
                style={{
                  padding: "13px",
                  marginBottom: "10px",
                  background: "#19243a",
                  borderRadius: "8px",
                  borderLeft: isWicket
                    ? "4px solid #ff6464"
                    : "4px solid #20c66b",
                }}
              >
                <strong style={{ color: "#35d47a" }}>
                  Over {Number(ball.over) + 1}.
                  {ball.ball_number} | Ball #{ball.seq}
                </strong>

                <h3 style={{ marginTop: "8px" }}>
                  {isWicket
                    ? "WICKET!"
                    : `${ball.total_runs ?? ball.runs ?? 0} runs`}
                </h3>

                <p style={{ marginTop: "5px" }}>
                  {ball.batter} vs {ball.bowler}
                </p>

                <p style={{ color: "#b9c8dc" }}>
                  {ball.commentary ||
                    "Waiting for AI commentary..."}
                </p>

                {ball.ai_commentary && (
                  <small
                    style={{
                      color: "#35d47a",
                      display: "flex",
                      alignItems: "center",
                      gap: "5px",
                      marginTop: "8px",
                    }}
                  >
                    <Sparkles size={14} />
                    Ollama AI Commentary
                  </small>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );

  // Main content.
  const renderContent = () => {
    if (loading) return <p>Loading matches...</p>;

    if (error) {
      return (
        <p style={{ color: "#ff6464" }}>
          Error: {error}
          <button onClick={fetchMatches}>Retry</button>
        </p>
      );
    }

    switch (activeTab) {
      case "Home":
        return (
          <>
            <section className="hero">
              <div>
                <span className="live-tag">
                  <Radio size={14} /> CRICKET LIVE
                </span>

                <h1>
                  Experience Cricket
                  <br />
                  Like Never Before.
                </h1>

                <p>
                  Every match. Every moment. Every fan.
                  Your cricket universe starts here.
                </p>

                <button
                  className="watch-btn"
                  onClick={() => setActiveTab("Live Scores")}
                >
                  <Play size={17} fill="currentColor" />
                  Explore Matches
                </button>
              </div>

              <div className="hero-ball">🏏</div>
            </section>

            <section className="section">
              <div className="section-heading">
                <h2>Match Center</h2>

                <span onClick={() => setActiveTab("Matches")}>
                  View All →
                </span>
              </div>

              <div className="match-grid">
                {matches.slice(0, 3).map((match) => (
                  <MatchCard key={match.id} match={match} />
                ))}
              </div>
            </section>

            <section className="section">
              <h2>Quick Access</h2>

              <div className="quick-grid">
                <div
                  className="quick-card"
                  onClick={() => setActiveTab("Live Scores")}
                >
                  <Activity />
                  <h3>Live Scores</h3>
                  <p>Follow every ball</p>
                </div>

                <div
                  className="quick-card"
                  onClick={() => setActiveTab("Leaderboard")}
                >
                  <Trophy />
                  <h3>Leaderboard</h3>
                  <p>See fan rankings</p>
                </div>

                <div
                  className="quick-card"
                  onClick={() => setActiveTab("Community")}
                >
                  <MessageCircle />
                  <h3>Fan Community</h3>
                  <p>Connect with fans</p>
                </div>
              </div>
            </section>
          </>
        );

      case "Live Scores":
        return renderLiveScores();

      case "Matches":
        return (
          <section className="section">
            <h2>All Matches</h2>

            <div className="match-grid">
              {matches.map((match) => (
                <MatchCard key={match.id} match={match} />
              ))}
            </div>

            {matches.length === 0 && (
              <p>No matches available.</p>
            )}
          </section>
        );

      case "Leaderboard":
        return (
          <section className="section">
            <h2>Fan Leaderboard</h2>

            {leaderboard.length > 0 ? (
              <div className="match-card">
                {leaderboard.map((player, index) => (
                  <div
                    className="match-footer"
                    key={player.user_id || index}
                  >
                    <span>
                      {player.rank || index + 1}. {player.name}
                    </span>

                    <strong>{player.points} points</strong>
                  </div>
                ))}
              </div>
            ) : (
              <p>No leaderboard points available yet.</p>
            )}
          </section>
        );

      case "Community":
        return (
          <section className="section">
            <h2>
              <Users size={22} /> Fan Community
            </h2>

            <div
              className="match-card"
              style={{
                minHeight: "420px",
                display: "flex",
                flexDirection: "column",
                gap: "15px",
              }}
            >
              <h3>
                <MessageCircle size={20} /> Krikbuzz Live Chat
              </h3>

              {!token ? (
                <p>Please login to use chat.</p>
              ) : (
                <>
                  <div
                    style={{
                      flex: 1,
                      minHeight: "250px",
                      maxHeight: "400px",
                      overflowY: "auto",
                      padding: "12px",
                      background: "#0d1426",
                      borderRadius: "10px",
                    }}
                  >
                    {chatLoading && (
                      <p>Loading messages...</p>
                    )}

                    {messages.length === 0 && !chatLoading && (
                      <p>
                        No messages yet. Start the conversation!
                      </p>
                    )}

                    {messages.map((message, index) => (
                      <div
                        key={message.id || index}
                        style={{
                          padding: "10px",
                          marginBottom: "8px",
                          background: "#19243a",
                          borderRadius: "8px",
                        }}
                      >
                        <strong style={{ color: "#35d47a" }}>
                          {message.user_name ||
                            message.username ||
                            message.user?.username ||
                            "Fan"}
                        </strong>

                        <p>{message.text}</p>

                        <small style={{ color: "#9caec5" }}>
                          {message.created_at
                            ? new Date(
                                message.created_at
                              ).toLocaleTimeString()
                            : ""}
                        </small>
                      </div>
                    ))}

                    <div ref={chatEndRef} />
                  </div>

                  {chatError && (
                    <p style={{ color: "#ff6464" }}>
                      {chatError}
                    </p>
                  )}

                  <form
                    onSubmit={sendChatMessage}
                    style={{
                      display: "flex",
                      gap: "10px",
                    }}
                  >
                    <input
                      type="text"
                      value={chatText}
                      onChange={(event) =>
                        setChatText(event.target.value)
                      }
                      placeholder="Type your message..."
                      maxLength={500}
                      style={{
                        flex: 1,
                        minWidth: 0,
                        padding: "12px",
                        borderRadius: "8px",
                        border: "1px solid #34415b",
                        background: "#0d1426",
                        color: "white",
                      }}
                    />

                    <button
                      type="submit"
                      disabled={!chatText.trim()}
                      style={{
                        padding: "12px 16px",
                        border: "none",
                        borderRadius: "8px",
                        background: "#20c66b",
                        color: "#071b11",
                        cursor: "pointer",
                      }}
                    >
                      <Send size={18} />
                    </button>
                  </form>
                </>
              )}
            </div>
          </section>
        );

      default:
        return <p>Select a menu item.</p>;
    }
  };

  return (
    <div className="app">
      <aside className="sidebar">
        <h2 className="logo">
          🏏 KRIKBUZZ<span>LIVE</span>
        </h2>

        <p className="menu-title">MENU</p>

        {menuItems.map((item) => {
          const Icon = item.icon;

          return (
            <button
              key={item.name}
              className={`menu-item ${
                activeTab === item.name ? "active" : ""
              }`}
              onClick={() => setActiveTab(item.name)}
            >
              <Icon size={19} />
              {item.name}
            </button>
          );
        })}

        <div className="sidebar-bottom">
          <Settings size={18} />
          Settings
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <h2>{activeTab}</h2>
            <p>Welcome to the world of cricket!</p>
          </div>

          <div className="top-actions">
            <Search />
            <Bell />
            <div className="avatar">P</div>
          </div>
        </header>

        {renderContent()}
      </main>
    </div>
  );
}

export default App;
