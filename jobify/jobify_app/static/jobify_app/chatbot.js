(() => {
    const root = document.querySelector(".jobify-chat");
    if (!root) return;

    const toggle = root.querySelector(".jobify-chat-toggle");
    const panel = root.querySelector(".jobify-chat-panel");
    const close = root.querySelector(".jobify-chat-close");
    const clear = root.querySelector(".jobify-chat-clear");
    const form = root.querySelector(".jobify-chat-form");
    const input = root.querySelector("#jobify-chat-input");
    const messages = root.querySelector(".jobify-chat-messages");
    const typing = root.querySelector(".jobify-chat-typing");
    const send = form.querySelector('button[type="submit"]');
    let history = [];

    const addMessage = (content, role) => {
        const message = document.createElement("p");
        message.className = `jobify-chat-message jobify-chat-message-${role}`;
        message.textContent = content;
        messages.appendChild(message);
        messages.scrollTop = messages.scrollHeight;
    };

    const setOpen = (open) => {
        panel.hidden = !open;
        toggle.setAttribute("aria-expanded", String(open));
        if (open) input.focus();
    };

    toggle.addEventListener("click", () => setOpen(panel.hidden));
    close.addEventListener("click", () => setOpen(false));
    clear.addEventListener("click", () => {
        history = [];
        messages.replaceChildren();
        const welcome = document.createElement("p");
        welcome.className = "jobify-chat-welcome";
        welcome.textContent = "Chat cleared. What can I help you with?";
        messages.appendChild(welcome);
    });

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const message = input.value.trim();
        if (!message || send.disabled) return;

        const previousHistory = history.slice(-4);
        addMessage(message, "user");
        history.push({ role: "user", content: message });
        input.value = "";
        send.disabled = true;
        typing.hidden = false;
        messages.scrollTop = messages.scrollHeight;

        try {
            const csrf = form.querySelector('[name="csrfmiddlewaretoken"]').value;
            const response = await fetch(root.dataset.endpoint, {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": csrf,
                },
                body: JSON.stringify({ message, history: previousHistory }),
            });
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || "The chat request failed.");
            addMessage(result.answer, "assistant");
            history.push({ role: "assistant", content: result.answer });
        } catch (error) {
            addMessage(error.message || "Unable to contact Jobify right now.", "assistant");
        } finally {
            typing.hidden = true;
            send.disabled = false;
            input.focus();
        }
    });
})();
