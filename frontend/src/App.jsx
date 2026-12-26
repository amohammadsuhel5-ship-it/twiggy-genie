const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

import { useEffect, useState } from "react";
import "./App.css";

const API_PROFILE = {
  diet: "veg",
  allergens: [],
  city: "Hyderabad",
  budget: 500,
  address: "",
};

const suggestions = [
  {
    icon: "🥗",
    title: "Healthy & fresh",
    text: "Find healthy vegetarian meals",
  },
  {
    icon: "🍽️",
    title: "Indian favourites",
    text: "Show me the best Indian food",
  },
  {
    icon: "🥘",
    title: "Budget friendly",
    text: "Find delicious food under ₹300",
  },
];

async function readResponse(response) {
  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(
      data.detail || data.message || `Request failed (${response.status})`
    );
  }

  return data;
}

function normalizeCheckoutResponse(data) {
  let result = data;

  if (typeof result?.result === "string") {
    try {
      result = JSON.parse(result.result);
    } catch {
      throw new Error("Invalid checkout response.");
    }
  }

  if (result?.success === false) {
    throw new Error(result.message || "Checkout operation failed.");
  }

  return result;
}

function App() {
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      text: "Namaste! I'm Genie, your personal food companion. 🌿\n\nTell me what you're craving today. I'll help you discover something delicious.",
    },
  ]);

  const [token, setToken] = useState("");
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [initializing, setInitializing] = useState(true);
  const [error, setError] = useState("");
  const [toolTrace, setToolTrace] = useState([]);

  // Live basket state
  const [cart, setCart] = useState({
    items: [],
    item_count: 0,
    total_amount: 0,
  });
  const [cartLoading, setCartLoading] = useState(false);
  const [cartError, setCartError] = useState("");

  // Checkout state
  const [checkoutLoading, setCheckoutLoading] = useState(false);
  const [checkoutConfirming, setCheckoutConfirming] = useState(false);
  const [checkoutPreview, setCheckoutPreview] = useState(null);
  const [checkoutError, setCheckoutError] = useState("");
  const [orderResult, setOrderResult] = useState(null);
  const [highValueConfirmed, setHighValueConfirmed] = useState(false);

  // Order tracking and cancellation
  const [orderTracking, setOrderTracking] = useState(null);
  const [trackingLoading, setTrackingLoading] = useState(false);
  const [trackingError, setTrackingError] = useState("");
  const [cancellingOrder, setCancellingOrder] = useState(false);
  const [cancellationMessage, setCancellationMessage] = useState("");

  useEffect(() => {
    initializeApp();
  }, []);

  async function fetchCart(accessToken) {
    if (!accessToken) return;

    setCartLoading(true);
    setCartError("");

    try {
      const response = await fetch(`${API_BASE}/api/cart`, {
        headers: {
          Authorization: `Bearer ${accessToken}`,
        },
      });

      const data = await readResponse(response);

      setCart({
        items: Array.isArray(data.items) ? data.items : [],
        item_count: data.item_count || 0,
        total_amount: data.total_amount || 0,
      });
    } catch (err) {
      setCartError(err.message || "Could not load your basket.");
    } finally {
      setCartLoading(false);
    }
  }

  async function previewOrder() {
    if (!token || cart.items.length === 0 || checkoutLoading) return;

    setCheckoutLoading(true);
    setCheckoutError("");
    setCheckoutPreview(null);
    setOrderResult(null);
    setOrderTracking(null);
    setTrackingError("");
    setCancellationMessage("");
    setHighValueConfirmed(false);

    try {
      const response = await fetch(`${API_BASE}/api/checkout/preview`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      const data = normalizeCheckoutResponse(
        await readResponse(response)
      );

      if (!data.confirmation_id || !Array.isArray(data.items)) {
        throw new Error(data.message || "Could not create order preview.");
      }

      setCheckoutPreview(data);
    } catch (err) {
      setCheckoutError(err.message || "Could not preview your order.");
    } finally {
      setCheckoutLoading(false);
    }
  }

  async function confirmOrder() {
    if (!checkoutPreview?.confirmation_id || checkoutConfirming) return;

    if (
      checkoutPreview.total_amount > 2000 &&
      !highValueConfirmed
    ) {
      setCheckoutError("Please confirm the high-value order first.");
      return;
    }

    setCheckoutConfirming(true);
    setCheckoutError("");

    try {
      const response = await fetch(`${API_BASE}/api/checkout/confirm`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          confirmation_id: checkoutPreview.confirmation_id,
          high_value_confirmed: highValueConfirmed,
        }),
      });

      const data = normalizeCheckoutResponse(
        await readResponse(response)
      );

      if (data.requires_additional_confirmation) {
        setCheckoutError(
          "This order requires additional high-value confirmation."
        );
        return;
      }

      if (!data.success || !data.order_id) {
        throw new Error(
          data.message || "Order placement was not confirmed."
        );
      }

      setOrderResult(data);
      setOrderTracking(null);
      setTrackingError("");
      setCancellationMessage("");
      setCheckoutPreview(null);
      setHighValueConfirmed(false);

      await fetchCart(token);
    } catch (err) {
      setCheckoutError(err.message || "Could not place your order.");
    } finally {
      setCheckoutConfirming(false);
    }
  }

  // Fetch the latest order status
  async function trackOrder() {
    if (!orderResult?.order_id || !token || trackingLoading) return;

    setTrackingLoading(true);
    setTrackingError("");

    try {
      const response = await fetch(
        `${API_BASE}/api/orders/${encodeURIComponent(orderResult.order_id)}`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      const data = normalizeCheckoutResponse(
        await readResponse(response)
      );

      if (!data.success) {
        throw new Error(data.message || "Could not track this order.");
      }

      setOrderTracking(data);

      setOrderResult((previous) => ({
        ...previous,
        status: data.status,
      }));
    } catch (err) {
      setTrackingError(err.message || "Unable to track order.");
    } finally {
      setTrackingLoading(false);
    }
  }

  // Cancel an order if its current status allows cancellation
  async function cancelOrder() {
    if (!orderResult?.order_id || !token || cancellingOrder) return;

    const confirmed = window.confirm(
      "Are you sure you want to cancel this order?"
    );

    if (!confirmed) return;

    setCancellingOrder(true);
    setCancellationMessage("");
    setTrackingError("");

    try {
      const response = await fetch(
        `${API_BASE}/api/orders/${encodeURIComponent(orderResult.order_id)}/cancel`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      const data = normalizeCheckoutResponse(
        await readResponse(response)
      );

      if (!data.success) {
        throw new Error(data.message || "Order cancellation failed.");
      }

      setOrderResult((previous) => ({
        ...previous,
        status: data.status,
      }));

      setOrderTracking((previous) => ({
        ...(previous || {}),
        status: data.status,
      }));

      setCancellationMessage("Your order was cancelled successfully.");
    } catch (err) {
      setCancellationMessage(
        err.message || "Could not cancel this order."
      );

      // Refresh the order status after a failed cancellation
      try {
        const response = await fetch(
          `${API_BASE}/api/orders/${encodeURIComponent(orderResult.order_id)}`,
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          }
        );

        const latest = normalizeCheckoutResponse(
          await readResponse(response)
        );

        if (latest.success) {
          setOrderTracking(latest);
          setOrderResult((previous) => ({
            ...previous,
            status: latest.status,
          }));
        }
      } catch {
        // Keep the original cancellation error visible.
      }
    } finally {
      setCancellingOrder(false);
    }
  }

  async function initializeApp() {
    setInitializing(true);
    setError("");

    try {
      let savedToken = localStorage.getItem("twiggy_access_token");

      if (savedToken) {
        try {
          const response = await fetch(`${API_BASE}/api/auth/me`, {
            headers: {
              Authorization: `Bearer ${savedToken}`,
            },
          });

          const data = await readResponse(response);

          setProfile(data.user);
          setToken(savedToken);

          await fetchCart(savedToken);

          setInitializing(false);
          return;
        } catch {
          localStorage.removeItem("twiggy_access_token");
          savedToken = null;
        }
      }

      const response = await fetch(`${API_BASE}/api/eval/token`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(API_PROFILE),
      });

      const data = await readResponse(response);

      if (!data.token) {
        throw new Error("The backend did not return an access token.");
      }

      localStorage.setItem("twiggy_access_token", data.token);
      setToken(data.token);

      const profileResponse = await fetch(`${API_BASE}/api/auth/me`, {
        headers: {
          Authorization: `Bearer ${data.token}`,
        },
      });

      const profileData = await readResponse(profileResponse);

      setProfile(profileData.user);

      await fetchCart(data.token);
    } catch (err) {
      setError(err.message || "Could not connect to Twiggy Genie.");
    } finally {
      setInitializing(false);
    }
  }

  async function sendMessage(value = message) {
    const text = value.trim();

    if (!text || loading || !token) return;

    const previousMessages = messages;

    const history = previousMessages
      .filter((item) => item.role === "user" || item.role === "assistant")
      .map((item) => ({
        role: item.role,
        content: item.text,
      }));

    setMessages((previous) => [
      ...previous,
      { role: "user", text },
    ]);

    setMessage("");
    setLoading(true);
    setError("");
    setToolTrace([]);

    try {
      const response = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          message: text,
          history,
        }),
      });

      const data = await readResponse(response);

      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          text: data.reply || "I couldn't generate a response. Please try again.",
        },
      ]);

      setToolTrace(
        Array.isArray(data.tool_trace) ? data.tool_trace : []
      );

      await fetchCart(token);
    } catch (err) {
      setError(err.message || "Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  function newConversation() {
    if (loading) return;

    setMessages([
      {
        role: "assistant",
        text: "A fresh start! What would you love to eat today? 🌿",
      },
    ]);

    setToolTrace([]);
    setError("");
    setMessage("");
  }

  function cancelPreview() {
    setCheckoutPreview(null);
    setCheckoutError("");
    setHighValueConfirmed(false);
  }

  function formatToolActivity(item) {
    if (typeof item === "string") return item;

    const name =
      item.tool ||
      item.name ||
      item.tool_name ||
      "MCP tool";

    const status = item.status || (item.success ? "success" : "");

    return status ? `${name} — ${status}` : name;
  }

  const formatPrice = (amount) =>
    `₹${Number(amount || 0).toFixed(2)}`;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="/">
          <div className="brand-mark">t.</div>
          <div>
            <h2>twiggy<span>genie</span></h2>
            <p>FOOD, MADE PERSONAL</p>
          </div>
        </a>

        <button className="new-chat" onClick={newConversation}>
          <span>＋</span> New conversation
        </button>

        <div className="nav-group">
          <p className="nav-heading">WORKSPACE</p>
          <button className="nav-item selected">
            <span>✧</span> Genie assistant
          </button>
          <button className="nav-item">
            <span>◷</span> Your orders
          </button>
          <button className="nav-item">
            <span>♡</span> Saved favourites
          </button>
        </div>

        <div className="sidebar-promo">
          <div className="promo-icon">✳</div>
          <p className="promo-title">Good food. Good mood.</p>
          <p className="promo-text">
            Your next favourite meal is just one conversation away.
          </p>
        </div>

        <div className="sidebar-profile">
          <div className="profile-avatar">G</div>
          <div className="profile-info">
            <strong>Guest explorer</strong>
            <span>{profile ? profile.city : "Connecting..."}</span>
          </div>
          <span className="profile-menu">···</span>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div>
            <div className="breadcrumb">YOUR SPACE <span>/</span> GENIE</div>
            <div className="assistant-status">
              <span className="status-dot" />
              {initializing
                ? "Connecting to Twiggy Genie..."
                : loading
                  ? "Genie is thinking..."
                  : "Your AI food companion"}
            </div>
          </div>
          <div className="topbar-right">
            <span className="topbar-label">MADE FOR YOUR TASTE</span>
            <div className="topbar-sparkle">✳</div>
          </div>
        </header>

        <section className="content">
          <div className="hero">
            <div className="hero-copy">
              <div className="hero-tag">
                <span>✳</span> A LITTLE MAGIC, A LOT OF FLAVOUR
              </div>
              <h1>
                What's on your
                <br />
                <em>mind</em> today?
              </h1>
              <p>
                From comfort food to new discoveries,
                <br className="desktop-break" />
                let's find something you'll love.
              </p>
            </div>
            <div className="hero-art">
              <div className="hero-orbit orbit-one" />
              <div className="hero-orbit orbit-two" />
              <div className="hero-food">🥑</div>
              <span className="floating-leaf leaf-one">✳</span>
              <span className="floating-leaf leaf-two">✦</span>
              <span className="floating-leaf leaf-three">·</span>
            </div>
          </div>

          <div className="chat-section">
            <div className="section-topline">
              <span>YOUR CONVERSATION</span>
              <span className="live-indicator">
                <i /> {loading ? "GENIE IS WORKING" : "READY TO CHAT"}
              </span>
            </div>

            <div className="messages">
              {messages.map((item, index) => (
                <div className={`message-row ${item.role}`} key={index}>
                  {item.role === "assistant" && (
                    <div className="bot-avatar">t.</div>
                  )}
                  <div>
                    <div className="message-author">
                      {item.role === "assistant" ? "GENIE" : "YOU"}
                    </div>
                    <div className="message-bubble">{item.text}</div>
                  </div>
                  {item.role === "user" && (
                    <div className="user-avatar">G</div>
                  )}
                </div>
              ))}

              {loading && (
                <div className="message-row assistant">
                  <div className="bot-avatar">t.</div>
                  <div>
                    <div className="message-author">GENIE</div>
                    <div className="message-bubble">
                      Thinking and checking your food options...
                    </div>
                  </div>
                </div>
              )}
            </div>

            {messages.length === 1 && (
              <div className="discovery">
                <div className="discovery-heading">
                  <div>
                    <span className="mini-label">A LITTLE INSPIRATION</span>
                    <h3>Not sure what to eat?</h3>
                  </div>
                  <span className="discovery-flower">✳</span>
                </div>
                <div className="suggestion-grid">
                  {suggestions.map((item) => (
                    <button
                      className="suggestion-card"
                      key={item.title}
                      onClick={() => sendMessage(item.text)}
                      disabled={loading || initializing}
                    >
                      <span className="suggestion-icon">{item.icon}</span>
                      <strong>{item.title}</strong>
                      <span className="suggestion-text">{item.text}</span>
                      <span className="suggestion-arrow">↗</span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {error && (
              <div
                role="alert"
                style={{
                  color: "#a33b32",
                  background: "#fff0ed",
                  padding: "12px 16px",
                  borderRadius: "10px",
                  margin: "12px 0",
                  fontSize: "13px",
                }}
              >
                {error}
                {!token && !initializing && (
                  <button
                    onClick={initializeApp}
                    style={{ marginLeft: "10px" }}
                  >
                    Retry connection
                  </button>
                )}
              </div>
            )}

            <div className="composer">
              <div className="composer-top">
                <textarea
                  value={message}
                  onChange={(event) => setMessage(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey) {
                      event.preventDefault();
                      sendMessage();
                    }
                  }}
                  placeholder="Tell Genie what you're craving..."
                  rows={2}
                  disabled={loading || initializing || !token}
                />
                <button
                  className="send-button"
                  onClick={() => sendMessage()}
                  disabled={!message.trim() || loading || initializing || !token}
                  aria-label="Send message"
                >
                  ↑
                </button>
              </div>
              <div className="composer-bottom">
                <span>✳ &nbsp; Your taste, your choice.</span>
                <span>ENTER TO SEND · SHIFT + ENTER FOR NEW LINE</span>
              </div>
            </div>
            <p className="disclaimer">
              Twiggy Genie is your AI food companion. Always review your order
              before confirming.
            </p>
          </div>
        </section>
      </main>

      <aside className="right-panel">
        <div className="right-header">
          <div>
            <span className="mini-label">YOUR FOOD JOURNEY</span>
            <h2>Your basket<span>.</span></h2>
          </div>
          <div className="basket-count">{cart.item_count}</div>
        </div>

        <div className="basket-card">
          {cartLoading ? (
            <div className="basket-art">
              <div className="basket-circle">⏳</div>
            </div>
          ) : cart.items.length === 0 ? (
            <>
              <div className="basket-art">
                <div className="basket-circle">🛒</div>
                <span className="basket-sparkle">✳</span>
              </div>
              <h3>A little room for delicious.</h3>
              <p>Your chosen dishes will find their home here.</p>
              <div className="basket-tip">
                <span>✦</span> Start a conversation with Genie to discover food.
              </div>
            </>
          ) : (
            <div className="cart-items">
              {cart.items.map((item) => (
                <div className="cart-item" key={item.dish_id}>
                  <div className="cart-item-info">
                    <strong>{item.dish_name}</strong>
                    <span>{item.restaurant_name}</span>
                    <span>
                      {formatPrice(item.unit_price)} × {item.quantity}
                    </span>
                  </div>
                  <strong className="cart-item-subtotal">
                    {formatPrice(item.subtotal)}
                  </strong>
                </div>
              ))}
            </div>
          )}

          {cartError && (
            <p role="alert" style={{ color: "#a33b32", fontSize: "12px" }}>
              {cartError}
              <button
                onClick={() => fetchCart(token)}
                style={{ marginLeft: "8px" }}
              >
                Retry
              </button>
            </p>
          )}
        </div>

        <div className="order-summary">
          <span className="mini-label">ORDER SUMMARY</span>
          <div className="summary-line">
            <span>Subtotal</span>
            <strong>{formatPrice(cart.total_amount)}</strong>
          </div>
          <div className="summary-line">
            <span>Delivery</span>
            <strong>Calculated at checkout</strong>
          </div>
          <div className="summary-total">
            <span>Total</span>
            <strong>{formatPrice(cart.total_amount)}</strong>
          </div>

          <button
            className="checkout-button"
            disabled={
              cart.items.length === 0 ||
              cartLoading ||
              checkoutLoading ||
              checkoutConfirming
            }
            onClick={previewOrder}
          >
            {checkoutLoading ? "Preparing preview..." : "Continue to checkout"}
            <span>→</span>
          </button>

          <p className="secure-note">✳ &nbsp; Your order, your confirmation.</p>
        </div>

        {checkoutError && (
          <div
            role="alert"
            style={{
              color: "#a33b32",
              background: "#fff0ed",
              padding: "12px",
              borderRadius: "10px",
              marginTop: "12px",
              fontSize: "12px",
            }}
          >
            {checkoutError}
          </div>
        )}

        {checkoutPreview && (
          <div
            className="basket-card"
            style={{ marginTop: "14px", padding: "16px" }}
          >
            <span className="mini-label">REVIEW BEFORE ORDERING</span>
            <h3 style={{ marginTop: "8px" }}>Your order preview</h3>

            {checkoutPreview.items.map((item, index) => (
              <div
                key={`${item.dish_id}-${index}`}
                className="cart-item"
                style={{ marginTop: "12px" }}
              >
                <div className="cart-item-info">
                  <strong>{item.dish_name}</strong>
                  <span>Quantity: {item.quantity}</span>
                  <span>{formatPrice(item.unit_price)} each</span>
                </div>
                <strong className="cart-item-subtotal">
                  {formatPrice(item.subtotal)}
                </strong>
              </div>
            ))}

            <div className="summary-total" style={{ marginTop: "14px" }}>
              <span>Order total</span>
              <strong>{formatPrice(checkoutPreview.total_amount)}</strong>
            </div>

            {checkoutPreview.total_amount > 2000 && (
              <label
                style={{
                  display: "flex",
                  gap: "9px",
                  alignItems: "flex-start",
                  marginTop: "14px",
                  fontSize: "12px",
                  lineHeight: 1.5,
                }}
              >
                <input
                  type="checkbox"
                  checked={highValueConfirmed}
                  onChange={(event) =>
                    setHighValueConfirmed(event.target.checked)
                  }
                />
                I understand this order exceeds ₹2,000 and I want to proceed.
              </label>
            )}

            <p style={{ fontSize: "11px", marginTop: "12px" }}>
              Preview only. Your order will not be placed until you confirm.
            </p>

            <button
              className="checkout-button"
              style={{ marginTop: "12px" }}
              disabled={
                checkoutConfirming ||
                (checkoutPreview.total_amount > 2000 &&
                  !highValueConfirmed)
              }
              onClick={confirmOrder}
            >
              {checkoutConfirming ? "Placing order..." : "Confirm and place order"}
            </button>

            <button
              onClick={cancelPreview}
              disabled={checkoutConfirming}
              style={{
                width: "100%",
                marginTop: "10px",
                padding: "10px",
                border: "1px solid #dedbd2",
                borderRadius: "10px",
                background: "transparent",
                cursor: "pointer",
              }}
            >
              Cancel preview
            </button>
          </div>
        )}

        {orderResult && (
          <div
            className="basket-card"
            style={{ marginTop: "14px", padding: "16px" }}
          >
            <span className="mini-label">ORDER CONFIRMED</span>

            <h3 style={{ marginTop: "8px" }}>
              {orderResult.status === "cancelled"
                ? "Your order was cancelled."
                : "Your order is placed!"}
            </h3>

            <p style={{ fontSize: "12px", marginTop: "8px" }}>
              Order ID:
            </p>

            <strong
              style={{
                fontSize: "11px",
                overflowWrap: "anywhere",
              }}
            >
              {orderResult.order_id}
            </strong>

            <div className="summary-line" style={{ marginTop: "12px" }}>
              <span>Status</span>
              <strong>
                {orderTracking?.status || orderResult.status || "placed"}
              </strong>
            </div>

            <div className="summary-total">
              <span>Paid total</span>
              <strong>{formatPrice(orderResult.total_amount)}</strong>
            </div>

            <button
              onClick={trackOrder}
              disabled={trackingLoading}
              style={{
                width: "100%",
                marginTop: "14px",
                padding: "11px",
                border: "none",
                borderRadius: "10px",
                background: "#245b43",
                color: "white",
                cursor: "pointer",
              }}
            >
              {trackingLoading ? "Checking order..." : "Track Order"}
            </button>

            {orderTracking && (
              <div style={{ marginTop: "12px", fontSize: "13px" }}>
                <strong>Latest order information</strong>

                <p style={{ marginTop: "8px" }}>
                  Status: {orderTracking.status}
                </p>

                <p>
                  Delivery address:{" "}
                  {orderTracking.delivery_address || "Not provided"}
                </p>

                {orderTracking.items?.map((item, index) => (
                  <p key={index}>
                    {item.dish_name} × {item.quantity}
                  </p>
                ))}
              </div>
            )}

            {trackingError && (
              <p
                role="alert"
                style={{
                  color: "#b42318",
                  fontSize: "12px",
                  marginTop: "10px",
                }}
              >
                {trackingError}
              </p>
            )}

            {cancellationMessage && (
              <p
                role="status"
                style={{ fontSize: "12px", marginTop: "10px" }}
              >
                {cancellationMessage}
              </p>
            )}

            {(orderTracking?.status || orderResult.status) === "placed" && (
              <button
                onClick={cancelOrder}
                disabled={cancellingOrder}
                style={{
                  width: "100%",
                  marginTop: "10px",
                  padding: "10px",
                  border: "1px solid #c75b45",
                  borderRadius: "10px",
                  background: "transparent",
                  color: "#b34b38",
                  cursor: "pointer",
                }}
              >
                {cancellingOrder ? "Cancelling..." : "Cancel Order"}
              </button>
            )}
          </div>
        )}

        <div className="activity-card">
          <div className="activity-heading">
            <div>
              <span className="mini-label">BEHIND THE SCENES</span>
              <h3>Genie's activity</h3>
            </div>
            <span className="activity-symbol">⌘</span>
          </div>

          <div className="activity-empty">
            {toolTrace.length === 0 ? (
              <>
                <div className="activity-pulse">✳</div>
                <p>
                  {loading
                    ? "Genie is processing your request..."
                    : "When Genie uses MCP tools, you'll see the activity here."}
                </p>
              </>
            ) : (
              <div style={{ width: "100%", textAlign: "left" }}>
                {toolTrace.map((item, index) => (
                  <div
                    key={index}
                    style={{
                      padding: "9px 0",
                      borderBottom: "1px solid #e9e6df",
                      fontSize: "12px",
                      overflowWrap: "anywhere",
                    }}
                  >
                    <strong>
                      {index + 1}. {formatToolActivity(item)}
                    </strong>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="activity-footer">
            <span /> MCP TOOL ACTIVITY
          </div>
        </div>

        <div className="right-footer">
          <span>MADE WITH ✳ FOR FOOD LOVERS</span>
          <span>TWIGGY GENIE · 2026</span>
        </div>
      </aside>
    </div>
  );
}

export default App;
