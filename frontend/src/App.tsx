

import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import "./App.css";

const API = "/api";
const TRACKING_INTERVAL = 15000;

type Profile = {
  id: string;
  name: string | null;
  email: string | null;
  address: string | null;
  city: string;
  diet: string;
  allergens: string[];
  budget: number | null;
};

type CartItem = {
  id: string;
  dish_id: string;
  dish_name: string;
  restaurant_name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
};

type Cart = {
  cart_id: string;
  items: CartItem[];
  subtotal: number;
  item_count: number;
};

type OrderItem = {
  dish_id: string;
  dish_name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
};

type OrderTracking = {
  order_id: string;
  restaurant_id: string;
  restaurant_name: string;
  status: string;
  items: OrderItem[];
  subtotal: number;
  total_amount: number;
  eta_minutes: number;
  item_count: number;
};

type Message = {
  role: "user" | "assistant";
  content: string;
};

type ToolActivity = {
  tool: string;
  status: "running" | "complete";
};

/* B3 — Group Orders response types */

type GroupOrderMember = {
  user_id: string;
  name: string | null;
  joined_at: string;
};

type GroupOrderItem = {
  dish_id: string;
  dish_name: string;
  contributor_user_id: string;
  contributor_name: string | null;
  quantity: number;
  unit_price: number;
  line_total: number;
};

type GroupOrder = {
  group_order_id: string;
  restaurant_id: string | null;
  restaurant_name: string | null;
  status: string;
  expires_at: string;
  members: GroupOrderMember[];
  items: GroupOrderItem[];
  subtotal: number;
  item_count: number;
};

type GroupOrderPreview = {
  group_order_id: string;
  restaurant_id: string;
  restaurant_name: string;
  items: GroupOrderItem[];
  subtotal: number;
  total_amount: number;
  eta_minutes: number;
  item_count: number;
  checkout_token: string;
  checkout_expires_at: string;
};

type CreateGroupResponse = {
  group_order_id: string;
  invite_token: string;
  invite_path: string;
  status: string;
  expires_at: string;
};

type JoinGroupResponse = {
  group_order_id: string;
  status: string;
  member_count: number;
};

type SpeechRecognitionResultLike = {
  [index: number]: {
    transcript: string;
  };
  isFinal: boolean;
};

type SpeechRecognitionEventLike = {
  results: SpeechRecognitionResultLike[];
};

type SpeechRecognitionErrorLike = {
  error: string;
};

type SpeechRecognitionLike = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};

type SpeechRecognitionConstructor = new () => SpeechRecognitionLike;

const newConversationId = () => crypto.randomUUID();

const terminalOrderStatuses = ["DELIVERED", "CANCELLED"];

const toolLabels: Record<string, string> = {
  search_restaurants: "Searching restaurants",
  get_menu: "Getting restaurant menu",
  add_to_cart: "Adding items to cart",
  view_cart: "Checking your cart",
  preview_order: "Preparing order preview",
  place_order: "Placing your order",
  track_order: "Tracking your order",
  cancel_order: "Processing cancellation",
};

function App() {
  const [token, setToken] = useState(
    () => localStorage.getItem("twiggy_token") || ""
  );

  const [profile, setProfile] = useState<Profile | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [order, setOrder] = useState<OrderTracking | null>(null);
  const [trackingError, setTrackingError] = useState("");
  const [lastTracked, setLastTracked] = useState<Date | null>(null);

  const [messages, setMessages] = useState<Message[]>([]);
  const [conversationId, setConversationId] = useState(newConversationId);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [authLoading, setAuthLoading] = useState(false);
  const [error, setError] = useState("");
  const [authMode, setAuthMode] = useState<"login" | "signup">("login");
  const [showProfile, setShowProfile] = useState(false);
  const [toolActivities, setToolActivities] = useState<ToolActivity[]>([]);

  /* B1 — Voice input state */

  const [voiceListening, setVoiceListening] = useState(false);
  const [voiceMessage, setVoiceMessage] = useState("");

  /* B3 — Group Orders state */

  const [activeGroup, setActiveGroup] = useState<GroupOrder | null>(null);
  const [groupPreview, setGroupPreview] =
    useState<GroupOrderPreview | null>(null);
  const [groupInviteToken, setGroupInviteToken] = useState("");
  const [groupInviteUrl, setGroupInviteUrl] = useState("");
  const [groupDishId, setGroupDishId] = useState("");
  const [groupQuantity, setGroupQuantity] = useState("1");
  const [groupLoading, setGroupLoading] = useState(false);
  const [groupError, setGroupError] = useState("");
  const [groupNotice, setGroupNotice] = useState("");
  const [groupIsCreator, setGroupIsCreator] = useState(false);

  const bottomRef = useRef<HTMLDivElement>(null);
  const trackingInProgress = useRef(false);
  const speechRecognitionRef = useRef<SpeechRecognitionLike | null>(null);

  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
    address: "",
    city: "Bengaluru",
    diet: "veg",
    allergens: "",
    budget: "500",
  });

  const authHeaders = {
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/json",
  };

  /* Stop speech recognition when the component unmounts */

  useEffect(() => {
    return () => {
      speechRecognitionRef.current?.abort();
    };
  }, []);

  /* B3 — Read an invite token from a shared /group/{token} URL */

  useEffect(() => {
    const match = window.location.pathname.match(/^\/group\/([^/]+)\/?$/);

    if (match?.[1]) {
      setGroupInviteToken(decodeURIComponent(match[1]));
    }
  }, []);

  async function loadProfile(authToken: string) {
    const response = await fetch(`${API}/profile`, {
      headers: { Authorization: `Bearer ${authToken}` },
    });

    if (!response.ok) throw new Error("Could not load your profile.");

    const data: Profile = await response.json();
    setProfile(data);
  }

  async function loadCart() {
    if (!token) return;

    try {
      const response = await fetch(`${API}/cart`, {
        headers: { Authorization: `Bearer ${token}` },
      });

      if (response.status === 401) {
        logout();
        return;
      }

      if (response.ok) setCart(await response.json());
    } catch {
      setError("Could not refresh your cart.");
    }
  }

  async function loadLatestOrder() {
    if (!token || trackingInProgress.current) return;

    trackingInProgress.current = true;

    try {
      const response = await fetch(`${API}/cart/orders/latest`, {
        headers: { Authorization: `Bearer ${token}` },
      });

      if (response.status === 401) {
        logout();
        return;
      }

      if (response.status === 404) {
        setOrder(null);
        setTrackingError("");
        return;
      }

      if (!response.ok) {
        throw new Error("Could not refresh order status.");
      }

      const data: OrderTracking = await response.json();
      setOrder(data);
      setTrackingError("");
      setLastTracked(new Date());
    } catch {
      setTrackingError("Unable to refresh order status. Please try again.");
    } finally {
      trackingInProgress.current = false;
    }
  }

  /* B3 — Authenticated Group Orders API helper */

  async function groupRequest<T>(
    path: string,
    options: RequestInit = {}
  ): Promise<T> {
    const response = await fetch(`${API}${path}`, {
      ...options,
      headers: {
        ...authHeaders,
        ...(options.headers || {}),
      },
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      throw new Error(
        data.detail ||
          data.message ||
          `Group Orders request failed (${response.status}).`
      );
    }

    return data as T;
  }

  async function refreshGroup(groupId: string) {
    const data = await groupRequest<GroupOrder>(
      `/group-orders/${encodeURIComponent(groupId)}`
    );

    setActiveGroup(data);
    return data;
  }

  /* B3 — Create a shared group */

  async function createGroup() {
    setGroupError("");
    setGroupNotice("");
    setGroupPreview(null);
    setGroupLoading(true);

    try {
      const data = await groupRequest<CreateGroupResponse>(
        "/group-orders",
        { method: "POST" }
      );

      setGroupIsCreator(true);
      setGroupInviteToken(data.invite_token);
      setGroupInviteUrl(
        `${window.location.origin}${data.invite_path}`
      );

      await refreshGroup(data.group_order_id);

      setGroupNotice(
        "Group created! Share the invite link with your friends."
      );
    } catch (err) {
      setGroupError(
        err instanceof Error ? err.message : "Could not create group."
      );
    } finally {
      setGroupLoading(false);
    }
  }

  /* B3 — Join a group using a token or shared URL */

  function extractInviteToken(value: string) {
    const trimmed = value.trim();

    if (!trimmed) return "";

    try {
      const url = new URL(trimmed);
      const match = url.pathname.match(/^\/group\/([^/]+)\/?$/);

      if (match?.[1]) return decodeURIComponent(match[1]);
    } catch {
      // The input may be a token rather than a complete URL.
    }

    const pathMatch = trimmed.match(/\/group\/([^/?#]+)/);

    if (pathMatch?.[1]) {
      return decodeURIComponent(pathMatch[1]);
    }

    return trimmed;
  }

  async function joinGroup() {
    const inviteToken = extractInviteToken(groupInviteToken);

    if (!inviteToken) {
      setGroupError("Enter a group invite link or token.");
      return;
    }

    setGroupError("");
    setGroupNotice("");
    setGroupPreview(null);
    setGroupLoading(true);

    try {
      const data = await groupRequest<JoinGroupResponse>(
        `/group-orders/join/${encodeURIComponent(inviteToken)}`,
        { method: "POST" }
      );

      setGroupIsCreator(false);
      setGroupInviteToken(inviteToken);
      setGroupInviteUrl("");
      await refreshGroup(data.group_order_id);

      setGroupNotice("You joined the group successfully!");
    } catch (err) {
      setGroupError(
        err instanceof Error ? err.message : "Could not join this group."
      );
    } finally {
      setGroupLoading(false);
    }
  }

  /* B3 — Add a dish to the shared group */

  async function addGroupItem(event: React.FormEvent) {
    event.preventDefault();

    if (!activeGroup) return;

    if (!groupDishId.trim()) {
      setGroupError("Enter a dish ID.");
      return;
    }

    setGroupError("");
    setGroupNotice("");
    setGroupLoading(true);

    try {
      await groupRequest<GroupOrder>(
        `/group-orders/${encodeURIComponent(activeGroup.group_order_id)}/items`,
        {
          method: "POST",
          body: JSON.stringify({
            dish_id: groupDishId.trim(),
            quantity: Number(groupQuantity),
          }),
        }
      );

      await refreshGroup(activeGroup.group_order_id);
      setGroupDishId("");
      setGroupQuantity("1");
      setGroupPreview(null);
      setGroupNotice("Item added to the group order.");
    } catch (err) {
      setGroupError(
        err instanceof Error ? err.message : "Could not add this item."
      );
    } finally {
      setGroupLoading(false);
    }
  }

  /* B3 — Creator previews the combined group order */

  async function previewGroup() {
    if (!activeGroup) return;

    setGroupError("");
    setGroupNotice("");
    setGroupLoading(true);

    try {
      const data = await groupRequest<GroupOrderPreview>(
        `/group-orders/${encodeURIComponent(activeGroup.group_order_id)}/preview`,
        { method: "POST" }
      );

      setGroupPreview(data);
      setGroupNotice("Review the combined order before confirming.");
      await refreshGroup(activeGroup.group_order_id);
    } catch (err) {
      setGroupError(
        err instanceof Error ? err.message : "Could not preview the group order."
      );
    } finally {
      setGroupLoading(false);
    }
  }

  /* B3 — Creator confirms using the preview checkout token */

  async function confirmGroup() {
    if (!activeGroup || !groupPreview) return;

    const confirmed = window.confirm(
      `Confirm this group order for ₹${Number(
        groupPreview.total_amount
      ).toFixed(2)}?`
    );

    if (!confirmed) return;

    setGroupError("");
    setGroupNotice("");
    setGroupLoading(true);

    try {
      const result = await groupRequest<Record<string, unknown>>(
        `/group-orders/${encodeURIComponent(activeGroup.group_order_id)}/confirm`,
        {
          method: "POST",
          body: JSON.stringify({
            checkout_token: groupPreview.checkout_token,
          }),
        }
      );

      const orderId =
        result.order_id || result.id || result.id;

      setGroupNotice(
        `Group order placed successfully!${
          orderId ? ` Order ID: ${String(orderId)}` : ""
        }`
      );

      setGroupPreview(null);
      await refreshGroup(activeGroup.group_order_id);
      await loadCart();
      await loadLatestOrder();
    } catch (err) {
      setGroupError(
        err instanceof Error ? err.message : "Could not confirm the group order."
      );
    } finally {
      setGroupLoading(false);
    }
  }

  /* B3 — Copy the invite link */

  async function copyGroupInvite() {
    if (!groupInviteUrl) return;

    try {
      await navigator.clipboard.writeText(groupInviteUrl);
      setGroupNotice("Invite link copied!");
    } catch {
      setGroupError(
        "Could not copy automatically. Select and copy the invite link."
      );
    }
  }

  function closeGroupPanel() {
    setActiveGroup(null);
    setGroupPreview(null);
    setGroupInviteToken("");
    setGroupInviteUrl("");
    setGroupDishId("");
    setGroupQuantity("1");
    setGroupError("");
    setGroupNotice("");
    setGroupIsCreator(false);
  }

  useEffect(() => {
    if (!token) return;

    loadProfile(token)
      .then(async () => {
        await loadCart();
        await loadLatestOrder();
      })
      .catch(() => {
        localStorage.removeItem("twiggy_token");
        setToken("");
        setProfile(null);
        setCart(null);
        setOrder(null);
      });
  }, [token]);

  useEffect(() => {
    if (!token || !order) return;
    if (terminalOrderStatuses.includes(order.status.toUpperCase())) return;

    const interval = window.setInterval(() => {
      loadLatestOrder();
    }, TRACKING_INTERVAL);

    return () => window.clearInterval(interval);
  }, [token, order?.order_id, order?.status]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading, toolActivities]);

  /* B1 — Start or stop browser speech recognition */

  function toggleVoiceInput() {
    if (voiceListening) {
      speechRecognitionRef.current?.stop();
      return;
    }

    setVoiceMessage("");

    const speechWindow = window as Window & {
      SpeechRecognition?: SpeechRecognitionConstructor;
      webkitSpeechRecognition?: SpeechRecognitionConstructor;
    };

    const SpeechRecognitionAPI =
      speechWindow.SpeechRecognition ||
      speechWindow.webkitSpeechRecognition;

    if (!SpeechRecognitionAPI) {
      setVoiceMessage(
        "Voice input is not supported in this browser. Please try Google Chrome."
      );
      return;
    }

    try {
      const recognition = new SpeechRecognitionAPI();

      recognition.lang = "en-IN";
      recognition.continuous = false;
      recognition.interimResults = true;

      recognition.onresult = (event) => {
        const transcript = Array.from(event.results)
          .map((result) => result[0].transcript)
          .join("")
          .trim();

        if (transcript) {
          setMessage(transcript);
        }
      };

      recognition.onerror = (event) => {
        if (
          event.error === "not-allowed" ||
          event.error === "service-not-allowed"
        ) {
          setVoiceMessage(
            "Microphone access was denied. Please allow microphone access in your browser."
          );
        } else if (event.error === "no-speech") {
          setVoiceMessage("No speech detected. Please try again.");
        } else {
          setVoiceMessage("Voice input failed. Please try again.");
        }

        setVoiceListening(false);
      };

      recognition.onend = () => {
        setVoiceListening(false);
        speechRecognitionRef.current = null;
      };

      speechRecognitionRef.current = recognition;
      setVoiceListening(true);
      recognition.start();
    } catch {
      setVoiceListening(false);
      speechRecognitionRef.current = null;
      setVoiceMessage("Could not start voice input. Please try again.");
    }
  }

  async function authenticate(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    setAuthLoading(true);

    try {
      const endpoint =
        authMode === "login" ? "/auth/login" : "/auth/signup";

      const payload =
        authMode === "login"
          ? { email: form.email, password: form.password }
          : {
              name: form.name,
              email: form.email,
              password: form.password,
              address: form.address,
              city: form.city,
              diet: form.diet,
              allergens: form.allergens
                .split(",")
                .map((item) => item.trim())
                .filter(Boolean),
              budget: form.budget ? Number(form.budget) : null,
            };

      const response = await fetch(`${API}${endpoint}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Authentication failed.");
      }

      localStorage.setItem("twiggy_token", data.token);
      setToken(data.token);
      setMessages([
        {
          role: "assistant",
          content: `Welcome to Twiggy Genie${form.name ? `, ${form.name}` : ""}! What would you like to eat today?`,
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setAuthLoading(false);
    }
  }

  async function sendMessage(event?: React.FormEvent) {
    event?.preventDefault();

    const text = message.trim();
    if (!text || loading) return;

    setMessage("");
    setError("");
    setVoiceMessage("");
    setToolActivities([]);

    setMessages((previous) => [
      ...previous,
      { role: "user", content: text },
      { role: "assistant", content: "" },
    ]);

    setLoading(true);

    try {
      const response = await fetch(`${API}/chat/stream`, {
        method: "POST",
        headers: authHeaders,
        body: JSON.stringify({
          message: text,
          conversation_id: conversationId,
        }),
      });

      if (response.status === 401) {
        logout();
        throw new Error("Your session expired. Please log in again.");
      }

      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(
          data.detail || "Genie could not process your message."
        );
      }

      if (!response.body) {
        throw new Error("Streaming response is unavailable.");
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let streamError = "";

      const handleEvent = (rawEvent: string): void => {
        const lines = rawEvent.split(/\r?\n/);
        let eventName = "message";
        let dataText = "";

        for (const line of lines) {
          if (line.startsWith("event:")) {
            eventName = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            dataText += line.slice(5).trim();
          }
        }

        if (!dataText) return;

        let data: Record<string, string>;

        try {
          data = JSON.parse(dataText);
        } catch {
          return;
        }

        if (eventName === "token" && data.text) {
          setMessages((previous) => {
            const updated = [...previous];
            const last = updated.length - 1;

            if (last >= 0 && updated[last].role === "assistant") {
              updated[last] = {
                ...updated[last],
                content: updated[last].content + data.text,
              };
            }

            return updated;
          });
        }

        if (eventName === "tool_start" && data.tool) {
          setToolActivities((previous) => [
            ...previous,
            { tool: data.tool, status: "running" },
          ]);
        }

        if (eventName === "tool_end" && data.tool) {
          setToolActivities((previous) => {
            const updated = [...previous];
            const index = updated.findIndex(
              (item) => item.tool === data.tool && item.status === "running"
            );

            if (index >= 0) {
              updated[index] = {
                ...updated[index],
                status: "complete",
              };
            }

            return updated;
          });
        }

        if (eventName === "error") {
          streamError = data.message || "Chat processing failed.";
        }
      };

      while (true) {
        const { value, done } = await reader.read();

        if (done) break;

        buffer += decoder.decode(value, { stream: true });

        const events = buffer.split(/\r?\n\r?\n/);
        buffer = events.pop() || "";

        for (const rawEvent of events) {
          handleEvent(rawEvent);
        }
      }

      buffer += decoder.decode();

      if (buffer.trim()) {
        handleEvent(buffer);
      }

      if (streamError) {
        throw new Error(streamError);
      }

      await loadCart();
      await loadLatestOrder();
    } catch (err) {
      const errorMessage =
        err instanceof Error ? err.message : "Chat request failed.";

      setError(errorMessage);

      setMessages((previous) => {
        const updated = [...previous];
        const last = updated.length - 1;

        if (
          last >= 0 &&
          updated[last].role === "assistant" &&
          !updated[last].content
        ) {
          updated.pop();
        }

        return updated;
      });
    } finally {
      setLoading(false);
      setToolActivities([]);
    }
  }

  function startNewChat() {
    setConversationId(newConversationId());
    setMessages([
      {
        role: "assistant",
        content: "Hello! I'm Twiggy Genie. What are you craving today?",
      },
    ]);
    setToolActivities([]);
    setError("");
  }

  function logout() {
    speechRecognitionRef.current?.abort();
    speechRecognitionRef.current = null;
    setVoiceListening(false);
    setVoiceMessage("");

    localStorage.removeItem("twiggy_token");
    setToken("");
    setProfile(null);
    setCart(null);
    setOrder(null);
    setTrackingError("");
    setLastTracked(null);
    setMessages([]);
    setToolActivities([]);
    setConversationId(newConversationId());

    closeGroupPanel();
  }

  function formatStatus(status: string) {
    return status.replace(/_/g, " ").toLowerCase().replace(/\b\w/g, (c) =>
      c.toUpperCase()
    );
  }

  if (!token || !profile) {
    return (
      <main className="auth-page">
        <section className="auth-card">
          <div className="brand-mark">🍜</div>
          <p className="eyebrow">YOUR PERSONAL FOOD ASSISTANT</p>
          <h1>
            Twiggy Genie<span>.</span>
          </h1>
          <p className="auth-subtitle">
            Delicious choices, thoughtful recommendations.
          </p>

          <div className="auth-tabs">
            <button
              className={authMode === "login" ? "active" : ""}
              onClick={() => setAuthMode("login")}
            >
              Login
            </button>
            <button
              className={authMode === "signup" ? "active" : ""}
              onClick={() => setAuthMode("signup")}
            >
              Create account
            </button>
          </div>

          <form onSubmit={authenticate} className="auth-form">
            {authMode === "signup" && (
              <label>
                Full name
                <input
                  required
                  value={form.name}
                  onChange={(e) =>
                    setForm({ ...form, name: e.target.value })
                  }
                  placeholder="Your name"
                />
              </label>
            )}

            <label>
              Email address
              <input
                required
                type="email"
                value={form.email}
                onChange={(e) =>
                  setForm({ ...form, email: e.target.value })
                }
                placeholder="you@example.com"
              />
            </label>

            <label>
              Password
              <input
                required
                type="password"
                minLength={authMode === "signup" ? 8 : 1}
                value={form.password}
                onChange={(e) =>
                  setForm({ ...form, password: e.target.value })
                }
                placeholder="Enter your password"
              />
            </label>

            {authMode === "signup" && (
              <>
                <label>
                  Delivery address
                  <input
                    required
                    minLength={5}
                    value={form.address}
                    onChange={(e) =>
                      setForm({ ...form, address: e.target.value })
                    }
                    placeholder="Your delivery address"
                  />
                </label>

                <label>
                  City
                  <input
                    required
                    value={form.city}
                    onChange={(e) =>
                      setForm({ ...form, city: e.target.value })
                    }
                  />
                </label>

                <label>
                  Dietary preference
                  <select
                    value={form.diet}
                    onChange={(e) =>
                      setForm({ ...form, diet: e.target.value })
                    }
                  >
                    <option value="veg">Vegetarian</option>
                    <option value="jain">Jain</option>
                    <option value="eggetarian">Eggetarian</option>
                    <option value="nonveg">Non-vegetarian</option>
                  </select>
                </label>

                <label>
                  Allergens (comma separated)
                  <input
                    value={form.allergens}
                    onChange={(e) =>
                      setForm({ ...form, allergens: e.target.value })
                    }
                    placeholder="Peanut, dairy, ..."
                  />
                </label>

                <label>
                  Budget (₹)
                  <input
                    type="number"
                    min="1"
                    step="0.01"
                    value={form.budget}
                    onChange={(e) =>
                      setForm({ ...form, budget: e.target.value })
                    }
                  />
                </label>
              </>
            )}

            {error && <p className="error-message">{error}</p>}

            <button className="primary-button" disabled={authLoading}>
              {authLoading
                ? "Please wait..."
                : authMode === "login"
                  ? "Login to Twiggy Genie →"
                  : "Create my account →"}
            </button>
          </form>
        </section>
      </main>
    );
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark small">T</div>
          <div>
            <strong>Twiggy Genie</strong>
            <span>Your food, your way</span>
          </div>
        </div>

        <div className="top-actions">
          <span className="user-greeting">
            Hello, {profile.name || "there"}
          </span>
          <button
            className="outline-button"
            onClick={() => setShowProfile(!showProfile)}
          >
            Profile
          </button>
          <button className="outline-button" onClick={logout}>
            Logout
          </button>
        </div>
      </header>

      {showProfile && (
        <section className="profile-strip">
          <div>
            <strong>{profile.name}</strong>
            <span>{profile.email}</span>
          </div>
          <div>
            <strong>{profile.city}</strong>
            <span>
              {profile.diet} · Budget ₹{profile.budget ?? "Not set"}
            </span>
          </div>
          <div>
            <strong>Allergens</strong>
            <span>{profile.allergens.join(", ") || "None listed"}</span>
          </div>
          <div>
            <strong>Delivery address</strong>
            <span>{profile.address || "Not set"}</span>
          </div>
        </section>
      )}

      {/* B3 — Group Orders panel */}

      <section className="group-orders-panel">
        <div className="group-orders-heading">
          <div>
            <p className="eyebrow">EAT TOGETHER</p>
            <h2>Group Orders</h2>
            <p>Start a shared order or join one created by a friend.</p>
          </div>
          {activeGroup && (
            <button
              className="outline-button"
              onClick={closeGroupPanel}
              disabled={groupLoading}
            >
              Close
            </button>
          )}
        </div>

        {!activeGroup ? (
          <>
            <div className="group-actions">
              <button
                className="primary-button"
                onClick={createGroup}
                disabled={groupLoading}
              >
                {groupLoading ? "Please wait..." : "+ Create a group"}
              </button>

              <div className="group-join-form">
                <input
                  value={groupInviteToken}
                  onChange={(e) => setGroupInviteToken(e.target.value)}
                  placeholder="Paste a group invite link or token"
                  aria-label="Group invite link or token"
                />
                <button
                  className="outline-button"
                  onClick={joinGroup}
                  disabled={groupLoading || !groupInviteToken.trim()}
                >
                  Join group
                </button>
              </div>
            </div>

            {window.location.pathname.startsWith("/group/") && (
              <p className="group-help">
                You opened a group invitation. Log in and select Join group
                to enter it.
              </p>
            )}
          </>
        ) : (
          <div className="group-content">
            <div className="group-summary">
              <div>
                <span className="group-label">Restaurant</span>
                <strong>
                  {activeGroup.restaurant_name || "Waiting for first item"}
                </strong>
              </div>
              <div>
                <span className="group-label">Status</span>
                <strong>{formatStatus(activeGroup.status)}</strong>
              </div>
              <div>
                <span className="group-label">Members</span>
                <strong>{activeGroup.members.length}</strong>
              </div>
              <div>
                <span className="group-label">Items</span>
                <strong>{activeGroup.item_count}</strong>
              </div>
            </div>

            {groupInviteUrl && (
              <div className="group-invite">
                <label htmlFor="group-invite-link">Share this invite link</label>
                <div>
                  <input
                    id="group-invite-link"
                    readOnly
                    value={groupInviteUrl}
                    onFocus={(e) => e.currentTarget.select()}
                  />
                  <button
                    className="outline-button"
                    onClick={copyGroupInvite}
                  >
                    Copy link
                  </button>
                </div>
              </div>
            )}

            <div className="group-members">
              <h3>Who's ordering?</h3>
              {activeGroup.members.map((member) => (
                <div className="group-member" key={member.user_id}>
                  <span className="group-member-avatar">
                    {(member.name || "F").charAt(0).toUpperCase()}
                  </span>
                  <span>{member.name || "Group member"}</span>
                </div>
              ))}
            </div>

            <div className="group-items">
              <h3>Shared items</h3>

              {!activeGroup.items.length ? (
                <p className="group-empty">
                  No items yet. Add the first dish to get started.
                </p>
              ) : (
                activeGroup.items.map((item, index) => (
                  <div
                    className="group-item"
                    key={`${item.dish_id}-${item.contributor_user_id}-${index}`}
                  >
                    <div>
                      <strong>{item.dish_name}</strong>
                      <span>
                        Added by {item.contributor_name || "Group member"} ·
                        Qty {item.quantity}
                      </span>
                    </div>
                    <strong>
                      ₹{Number(item.line_total).toFixed(2)}
                    </strong>
                  </div>
                ))
              )}
            </div>

            <div className="group-subtotal">
              <span>Group subtotal</span>
              <strong>₹{Number(activeGroup.subtotal).toFixed(2)}</strong>
            </div>

            <form className="group-add-form" onSubmit={addGroupItem}>
              <h3>Add a dish</h3>
              <p>
                Enter the dish ID from the restaurant menu. Everyone in the
                group must order from the same restaurant.
              </p>
              <div>
                <input
                  value={groupDishId}
                  onChange={(e) => setGroupDishId(e.target.value)}
                  placeholder="Dish ID (e.g. D0001)"
                  maxLength={10}
                  required
                />
                <input
                  type="number"
                  min="1"
                  max="20"
                  value={groupQuantity}
                  onChange={(e) => setGroupQuantity(e.target.value)}
                  aria-label="Quantity"
                  required
                />
                <button
                  className="primary-button"
                  type="submit"
                  disabled={groupLoading}
                >
                  Add item
                </button>
              </div>
            </form>

            {groupIsCreator && (
              <div className="group-checkout">
                <button
                  className="outline-button"
                  onClick={previewGroup}
                  disabled={groupLoading || activeGroup.items.length === 0}
                >
                  Preview group order
                </button>

                {groupPreview && (
                  <div className="group-preview">
                    <p className="eyebrow">ORDER PREVIEW</p>
                    <h3>{groupPreview.restaurant_name}</h3>

                    <div className="group-preview-row">
                      <span>Items</span>
                      <strong>{groupPreview.item_count}</strong>
                    </div>
                    <div className="group-preview-row">
                      <span>Subtotal</span>
                      <strong>
                        ₹{Number(groupPreview.subtotal).toFixed(2)}
                      </strong>
                    </div>
                    <div className="group-preview-row">
                      <span>Total amount</span>
                      <strong>
                        ₹{Number(groupPreview.total_amount).toFixed(2)}
                      </strong>
                    </div>
                    <div className="group-preview-row">
                      <span>Estimated delivery</span>
                      <strong>{groupPreview.eta_minutes} min</strong>
                    </div>

                    <p className="group-expiry">
                      Confirm before{" "}
                      {new Date(
                        groupPreview.checkout_expires_at
                      ).toLocaleTimeString("en-IN", {
                        timeZone: "Asia/Kolkata",
                      })}{" "}
                      IST.
                    </p>

                    <button
                      className="primary-button"
                      onClick={confirmGroup}
                      disabled={groupLoading}
                    >
                      Confirm group order
                    </button>
                  </div>
                )}
              </div>
            )}

            {!groupIsCreator && (
              <p className="group-help">
                You can add items to this group. The group creator handles
                the final preview and confirmation.
              </p>
            )}
          </div>
        )}

        {groupError && (
          <p className="error-message group-feedback">{groupError}</p>
        )}

        {groupNotice && (
          <p className="group-notice">{groupNotice}</p>
        )}
      </section>

      <div className="workspace">
        <section className="chat-panel">
          <div className="chat-heading">
            <div>
              <p className="eyebrow">AI FOOD COMPANION</p>
              <h2>What are we craving today?</h2>
              <p>
                Discover restaurants, explore menus, and order naturally.
              </p>
            </div>
            <button className="outline-button" onClick={startNewChat}>
              + New chat
            </button>
          </div>

          <div className="suggestions">
            {[
              "Find vegetarian restaurants near me",
              "Show me the menu",
              "Suggest something under ₹300",
            ].map((suggestion) => (
              <button
                key={suggestion}
                onClick={() => setMessage(suggestion)}
              >
                {suggestion}
              </button>
            ))}
          </div>

          <div className="messages">
            {messages.length === 0 && (
              <div className="welcome-message">
                <div className="welcome-icon">✦</div>
                <h3>Namaste, {profile.name || "foodie"}!</h3>
                <p>
                  Tell me what you're in the mood for. I'll help you find
                  something delicious while respecting your preferences.
                </p>
              </div>
            )}

            {messages.map((item, index) => (
              <div className={`message-row ${item.role}`} key={index}>
                {item.role === "assistant" && (
                  <div className="message-avatar">T</div>
                )}
                <div className="message-bubble">
                  <div className="message-label">
                    {item.role === "assistant" ? "Twiggy Genie" : "You"}
                  </div>
                  <div className="message-content">
                    {item.role === "assistant" ? (
                      <ReactMarkdown>
                        {item.content || (loading ? " " : "")}
                      </ReactMarkdown>
                    ) : (
                      item.content
                    )}
                  </div>
                </div>
              </div>
            ))}

            {loading && toolActivities.length > 0 && (
              <div className="tool-activity">
                {toolActivities.map((activity, index) => (
                  <div
                    className="tool-activity-item"
                    key={`${activity.tool}-${index}`}
                  >
                    <span className="tool-activity-icon">
                      {activity.status === "complete" ? "✓" : "◌"}
                    </span>
                    <span>
                      {toolLabels[activity.tool] || activity.tool}
                    </span>
                    <span className="tool-activity-status">
                      {activity.status === "complete" ? "Done" : "Working"}
                    </span>
                  </div>
                ))}
              </div>
            )}

            {loading && toolActivities.length === 0 && (
              <div className="message-row assistant">
                <div className="message-avatar">T</div>
                <div className="message-bubble typing">
                  Genie is thinking<span>.</span><span>.</span><span>.</span>
                </div>
              </div>
            )}

            <div ref={bottomRef} />
          </div>

          {error && <p className="error-message chat-error">{error}</p>}

          <form className="composer" onSubmit={sendMessage}>
            <input
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="Ask Genie what you'd like to eat..."
              disabled={loading}
            />

            <button
              type="button"
              className={`voice-button ${voiceListening ? "listening" : ""}`}
              onClick={toggleVoiceInput}
              disabled={loading}
              title={voiceListening ? "Stop listening" : "Start voice input"}
              aria-label={voiceListening ? "Stop listening" : "Start voice input"}
            >
              <svg
                viewBox="0 0 24 24"
                width="23"
                height="23"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <rect x="9" y="2.5" width="6" height="12" rx="3" />
                <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3M8.5 21h7" />
              </svg>
            </button>

            <button
              type="submit"
              className="send-button"
              disabled={loading || !message.trim()}
            >
              {loading ? "..." : "Send ➤"}
            </button>
          </form>

          {voiceMessage && (
            <p className="voice-message">{voiceMessage}</p>
          )}

          {voiceListening && (
            <p className="voice-message listening-text">
              Listening... Speak now.
            </p>
          )}

          <p className="privacy-note">
            Genie uses your profile to respect your food preferences.
          </p>
        </section>

        <aside className="cart-panel">
          {order && (
            <section className="order-tracking">
              <div className="cart-heading">
                <div>
                  <p className="eyebrow">LIVE ORDER UPDATES</p>
                  <h2>Track your order</h2>
                </div>
                <button
                  className="refresh-button"
                  onClick={loadLatestOrder}
                  title="Refresh order status"
                >
                  ↻
                </button>
              </div>

              <div className="order-status-card">
                <span className="order-status-label">Current status</span>
                <strong className="order-status-value">
                  {formatStatus(order.status)}
                </strong>
                <p>{order.restaurant_name}</p>
                <div className="order-tracking-details">
                  <div>
                    <span>Order</span>
                    <strong>#{order.order_id.slice(-8)}</strong>
                  </div>
                  <div>
                    <span>ETA</span>
                    <strong>{order.eta_minutes} min</strong>
                  </div>
                  <div>
                    <span>Total</span>
                    <strong>₹{Number(order.total_amount).toFixed(2)}</strong>
                  </div>
                </div>

                <div className="order-tracking-items">
                  {order.items.map((item) => (
                    <div key={item.dish_id}>
                      <span>{item.dish_name} × {item.quantity}</span>
                      <strong>₹{Number(item.line_total).toFixed(2)}</strong>
                    </div>
                  ))}
                </div>

                <p className="tracking-updated">
                  {lastTracked
                    ? `Last updated ${lastTracked.toLocaleTimeString()}`
                    : "Waiting for update"}
                </p>

                {trackingError && (
                  <p className="error-message">{trackingError}</p>
                )}

                {terminalOrderStatuses.includes(order.status.toUpperCase()) && (
                  <p className="tracking-complete">
                    This order is {formatStatus(order.status).toLowerCase()}.
                  </p>
                )}
              </div>
            </section>
          )}

          <div className="cart-heading">
            <div>
              <p className="eyebrow">YOUR SELECTION</p>
              <h2>
                Your cart <span>({cart?.item_count ?? 0})</span>
              </h2>
            </div>
            <button
              className="refresh-button"
              onClick={loadCart}
              title="Refresh cart"
            >
              ↻
            </button>
          </div>

          {!cart?.items?.length ? (
            <div className="empty-cart">
              <div className="empty-cart-icon">♡</div>
              <h3>Your cart is waiting</h3>
              <p>
                Ask Genie to find something delicious and add it here.
              </p>
            </div>
          ) : (
            <>
              <div className="cart-items">
                {cart.items.map((item) => (
                  <div className="cart-item" key={item.id}>
                    <div className="food-dot">✦</div>
                    <div className="cart-item-info">
                      <strong>{item.dish_name}</strong>
                      <span>{item.restaurant_name}</span>
                      <span>Qty: {item.quantity}</span>
                    </div>
                    <strong>
                      ₹{Number(item.line_total).toFixed(2)}
                    </strong>
                  </div>
                ))}
              </div>

              <div className="cart-total">
                <span>Subtotal</span>
                <strong>₹{Number(cart.subtotal).toFixed(2)}</strong>
              </div>

              <p className="cart-hint">
                Ask Genie to preview your order. You'll be asked to confirm
                before it is placed.
              </p>
            </>
          )}

          <div className="cart-footer">
            <div className="secure-note">✦ Preferences-aware ordering</div>
            <span>Powered by Twiggy Genie AI</span>
          </div>
        </aside>
      </div>
    </main>
  );
}

export default App;
