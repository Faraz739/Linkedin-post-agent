import json
import re
import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import requests
import streamlit as st
from groq import APIError, Groq, RateLimitError

# ==============================================================================
# 1. PAGE CONFIGURATION & CUSTOM STYLING
# ==============================================================================
st.set_page_config(
    page_title="LinkedIn Post Agent",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="collapsed",
)

CUSTOM_CSS = """
<style>
    /* Sticky Top Collection Bar */
    .top-bar {
        position: sticky;
        top: 0;
        z-index: 999;
        background-color: #ffffff;
        border-bottom: 1px solid #e0e0e0;
        padding: 12px 20px;
        margin: -3rem -3rem 1.5rem -3rem;
        display: flex;
        justify-content: space-between;
        align-items: center;
        box-shadow: 0 2px 6px rgba(0, 0, 0, 0.04);
    }
    .brand-title {
        font-size: 1.35rem;
        font-weight: 700;
        color: #0a66c2;
        display: flex;
        align-items: center;
        gap: 8px;
    }
    .status-group {
        display: flex;
        gap: 12px;
        align-items: center;
    }
    .badge-ok {
        background-color: #e6f4ea;
        color: #137333;
        padding: 4px 10px;
        border-radius: 12px;
        font-size: 0.8rem;
        font-weight: 600;
        border: 1px solid #ceead6;
    }
    .badge-warn {
        background-color: #fce8e6;
        color: #c5221f;
        padding: 4px 10px;
        border-radius: 12px;
        font-size: 0.8rem;
        font-weight: 600;
        border: 1px solid #fad2cf;
    }

    /* Native LinkedIn Feed Preview Card */
    .li-card {
        background-color: #ffffff;
        border: 1px solid #e0e0e0;
        border-radius: 10px;
        padding: 16px;
        font-family: -apple-system, system-ui, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
        color: #191919;
        box-shadow: 0 1px 3px rgba(0,0,0,0.08);
    }
    .li-header {
        display: flex;
        align-items: center;
        gap: 10px;
        margin-bottom: 12px;
    }
    .li-avatar {
        width: 48px;
        height: 48px;
        border-radius: 50%;
        background: linear-gradient(135deg, #0a66c2, #004182);
        color: white;
        font-weight: 700;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.1rem;
    }
    .li-author-name {
        font-weight: 600;
        font-size: 0.95rem;
        color: #191919;
        line-height: 1.2;
    }
    .li-author-sub {
        font-size: 0.78rem;
        color: #666666;
        line-height: 1.3;
    }
    .li-body {
        font-size: 0.92rem;
        line-height: 1.48;
        white-space: pre-wrap;
        word-wrap: break-word;
        color: #191919;
        margin-bottom: 14px;
    }
    .li-footer {
        border-top: 1px solid #ebebeb;
        padding-top: 10px;
        display: flex;
        justify-content: space-around;
        color: #666666;
        font-size: 0.85rem;
        font-weight: 600;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# ==============================================================================
# 2. UNICODE & LINKEDIN NATIVE FORMATTING ENGINE
# ==============================================================================
BOLD_MAP = str.maketrans(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
    "𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭𝗮𝗯𝗰𝗱𝗲𝗳𝗴𝗵𝗶𝗷𝗸𝗹𝗺𝗻𝗼𝗽𝗾𝗿𝘀𝘁𝘂𝘃𝘄𝘅𝘆𝘇𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵",
)

ITALIC_MAP = str.maketrans(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
    "𝘈𝘉𝘊𝘋𝘌𝘍𝘎𝘏𝘐𝘑𝘒𝘓𝘔𝘕𝘖𝘗𝘘𝘙𝘚𝘛𝘜𝘝𝘞𝘟𝘠𝘡𝘢𝘣𝘤𝘥𝘦𝘧𝘨𝘩𝘪𝘫𝘬𝘭𝘮𝘯𝘰𝘱𝘲𝘳𝘴𝘵𝘶𝘷𝘸𝘹𝘺𝘻",
)


def to_unicode_bold(text: str) -> str:
    """Converts standard ASCII alphanumeric characters to Mathematical Sans-Serif Bold."""
    return text.translate(BOLD_MAP)


def to_unicode_italic(text: str) -> str:
    """Converts standard ASCII alphabetic characters to Mathematical Sans-Serif Italic."""
    return text.translate(ITALIC_MAP)


def format_for_linkedin_native(raw_text: str) -> str:
    """
    Converts Markdown syntax (**bold**, *italic*, markdown bullets) into
    LinkedIn-native Unicode typography and clean scannable spacing.
    """
    if not raw_text:
        return ""

    # Convert **bold** to Unicode Bold
    formatted = re.sub(
        r"\*\*(.+?)\*\*",
        lambda m: to_unicode_bold(m.group(1)),
        raw_text,
    )

    # Convert *italic* or _italic_ to Unicode Italic
    formatted = re.sub(
        r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)",
        lambda m: to_unicode_italic(m.group(1)),
        formatted,
    )

    # Normalize markdown bullets (- or *) at line starts to clean Unicode bullets
    formatted = re.sub(r"(?m)^[\-\*]\s+", "• ", formatted)

    # Normalize excessive newlines (max 2 consecutive newlines for clean breathing room)
    formatted = re.sub(r"\n{3,}", "\n\n", formatted)

    return formatted.strip()


def sanitize_linkedin_little_text(text: str) -> str:
    """
    Guardrail: LinkedIn's REST /rest/posts 'commentary' field uses 'Little Text Format'.
    Certain unescaped characters (like parentheses or brackets in specific sequences)
    can trigger 400 syntax errors or unintended entity parsing if malformed.
    This sanitizes control characters and ensures valid UTF-8 payload safety.
    """
    # Remove null bytes and non-printable control chars except newline/tab
    cleaned = "".join(ch for ch in text if ch in ("\n", "\t") or ord(ch) >= 32)
    return cleaned.strip()


# ==============================================================================
# 3. SECRETS & SESSION STATE INITIALIZATION
# ==============================================================================
def get_secret_safe(key: str, default: str = "") -> str:
    """Safely fetches secrets from st.secrets without raising KeyError."""
    try:
        return str(st.secrets.get(key, default)).strip()
    except Exception:
        return default


def init_session_state() -> None:
    defaults = {
        "draft_post": "",
        "saved_collections": [],
        "author_name": get_secret_safe("LINKEDIN_AUTHOR_NAME", "Your Name"),
        "author_headline": get_secret_safe(
            "LINKEDIN_AUTHOR_HEADLINE", "Full-Stack Engineer | AI Builder"
        ),
        "last_published_id": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


init_session_state()


# ==============================================================================
# 4. DEVELOPER CONFIGURATION SIDEBAR & GUARDRAILS
# ==============================================================================
with st.sidebar:
    st.header("⚙️ Developer Configuration")
    st.caption("Override secrets or tune generation guardrails.")

    groq_api_key = st.text_input(
        "Groq API Key",
        value=get_secret_safe("GROQ_API_KEY"),
        type="password",
        help="Loaded from st.secrets['GROQ_API_KEY'] by default.",
    )

    linkedin_token = st.text_input(
        "LinkedIn Access Token",
        value=get_secret_safe("LINKEDIN_ACCESS_TOKEN"),
        type="password",
        help="OAuth 2.0 token with 'w_member_social' scope.",
    )

    linkedin_urn = st.text_input(
        "LinkedIn Person URN",
        value=get_secret_safe("LINKEDIN_PERSON_URN"),
        placeholder="urn:li:person:XXXXXXXXXX",
        help="Your LinkedIn member URN (e.g., urn:li:person:abc123XYZ).",
    )

    st.divider()
    st.subheader("🧠 Model Parameters")

    model_choice = st.selectbox(
        "Groq Model",
        options=[
            "llama-3.3-70b-versatile",
            "openai/gpt-oss-120b",
            "llama-3.1-8b-instant",
            "mixtral-8x7b-32768",
        ],
        index=0,
    )

    temperature = st.slider(
        "Creativity (Temperature)",
        min_value=0.0,
        max_value=1.2,
        value=0.7,
        step=0.05,
    )

    st.divider()
    st.subheader("👤 Preview Profile Metadata")
    st.session_state.author_name = st.text_input(
        "Display Name", value=st.session_state.author_name
    )
    st.session_state.author_headline = st.text_input(
        "Headline", value=st.session_state.author_headline
    )


# ==============================================================================
# 5. TOP STICKY NAVIGATION / COLLECTION BAR
# ==============================================================================
groq_connected = bool(groq_api_key and groq_api_key.startswith("gsk_"))
li_connected = bool(linkedin_token and linkedin_urn.startswith("urn:li:person:"))

groq_badge = (
    '<span class="badge-ok">● Groq API Ready</span>'
    if groq_connected
    else '<span class="badge-warn">● Groq Key Missing</span>'
)
li_badge = (
    '<span class="badge-ok">● LinkedIn OAuth Connected</span>'
    if li_connected
    else '<span class="badge-warn">● LinkedIn Credentials Missing</span>'
)

st.markdown(
    f"""
    <div class="top-bar">
        <div class="brand-title">
            <span>💼 LinkedIn Post Agent</span>
            <span style="font-size:0.75rem; font-weight:500; color:#555; background:#f0f2f6; padding:2px 8px; border-radius:6px;">
                Production v1.0
            </span>
        </div>
        <div class="status-group">
            {groq_badge}
            {li_badge}
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)


# ==============================================================================
# 6. GROQ AI GENERATION ENGINE
# ==============================================================================
def generate_linkedin_post(
    api_key: str,
    model: str,
    temp: float,
    topic: str,
    context: str,
    tone: str,
    audience: str,
    hook_style: str,
    cta_style: str,
    length_mode: str,
) -> Tuple[bool, str]:
    """Generates a high-converting LinkedIn post using Groq Python SDK."""
    if not api_key:
        return False, "Groq API key is missing. Configure it in secrets.toml or the sidebar."

    if not topic.strip():
        return False, "Please enter a topic or core idea before generating."

    length_instruction = {
        "Concise Punch (600 - 1,000 chars)": "Keep the post punchy and concise, strictly between 600 and 1,000 characters.",
        "Standard Deep-Dive (1,200 - 1,800 chars)": "Write a comprehensive, scannable deep-dive between 1,200 and 1,800 characters.",
        "Long-Form Authority (2,200 - 2,900 chars)": "Write an exhaustive, high-value long-form authority post between 2,200 and 2,900 characters. Do not exceed 2,950 characters.",
    }.get(length_mode, "Write a well-paced post around 1,500 characters.")

    system_prompt = (
        "You are an elite LinkedIn Ghostwriter and Content Strategist. "
        "Your job is to write viral, authentic, high-retention LinkedIn posts.\n\n"
        "STRICT RULES:\n"
        "1. Start with a scroll-stopping 1-2 line hook matching the requested Hook Style.\n"
        "2. Use short paragraphs (1-2 sentences max) with ample white space for mobile readability.\n"
        "3. Use **double asterisks** sparingly for key takeaways (they will be converted to Unicode Bold).\n"
        "4. Use '-' for bullet points where listing frameworks, lessons, or steps.\n"
        "5. Avoid cringey clichés ('In today's fast-paced digital landscape', 'Game-changer', 'Delve').\n"
        "6. End with a clear, natural Call-To-Action matching the user's preference.\n"
        "7. Include 3 to 5 relevant, niche hashtags at the very bottom.\n"
        "8. Output ONLY the post content—no introductory chatter, no quotation marks wrapping the post."
    )

    user_prompt = (
        f"TOPIC: {topic.strip()}\n"
        f"ADDITIONAL CONTEXT / NOTES: {context.strip() if context.strip() else 'None provided'}\n"
        f"TARGET AUDIENCE: {audience}\n"
        f"TONE: {tone}\n"
        f"HOOK STYLE: {hook_style}\n"
        f"CALL-TO-ACTION (CTA): {cta_style}\n"
        f"LENGTH REQUIREMENT: {length_instruction}\n"
    )

    try:
        client = Groq(api_key=api_key)
        completion = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temp,
            max_tokens=2048,
        )
        raw_output = completion.choices[0].message.content or ""
        native_post = format_for_linkedin_native(raw_output)
        return True, native_post

    except RateLimitError:
        return False, "Groq API rate limit reached. Please wait a few seconds and try again."
    except APIError as e:
        return False, f"Groq API error ({e.status_code}): {e.message}"
    except Exception as e:
        return False, f"Unexpected generation error: {str(e)}"


# ==============================================================================
# 7. LINKEDIN REST API PUBLISHER
# ==============================================================================
def publish_to_linkedin(
    access_token: str,
    person_urn: str,
    post_text: str,
    visibility: str = "PUBLIC",
) -> Tuple[bool, str]:
    """
    Publishes a text post directly to LinkedIn using the modern /rest/posts API.
    """
    if not access_token or not person_urn:
        return False, "Missing LinkedIn Access Token or Person URN."

    if not person_urn.startswith("urn:li:person:"):
        return False, "Invalid Person URN format. Must start with 'urn:li:person:'."

    sanitized_text = sanitize_linkedin_little_text(post_text)
    if not sanitized_text:
        return False, "Post content cannot be empty."

    if len(sanitized_text) > 3000:
        return (
            False,
            f"Post exceeds LinkedIn's 3,000-character limit ({len(sanitized_text)} chars). Please trim it slightly.",
        )

    url = "https://api.linkedin.com/rest/posts"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "X-Restli-Protocol-Version": "2.0.0",
        "LinkedIn-Version": "202411",  # Active versioned REST API header
    }

    payload = {
        "author": person_urn,
        "commentary": sanitized_text,
        "visibility": visibility,
        "distribution": {
            "feedDistribution": "MAIN_FEED",
            "targetEntities": [],
            "thirdPartyDistributionChannels": [],
        },
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }

    try:
        response = requests.post(
            url,
            headers=headers,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            timeout=20,
        )

        if response.status_code in (200, 201):
            post_urn = response.headers.get("x-restli-id") or response.headers.get(
                "X-RestLi-Id", "Published"
            )
            return True, post_urn

        # Parse LinkedIn error payload cleanly
        try:
            err_data = response.json()
            err_msg = err_data.get("message", response.text)
        except Exception:
            err_msg = response.text

        return False, f"LinkedIn API Error ({response.status_code}): {err_msg}"

    except requests.exceptions.Timeout:
        return False, "Request to LinkedIn API timed out. Please try again."
    except requests.exceptions.RequestException as e:
        return False, f"Network error connecting to LinkedIn: {str(e)}"


# ==============================================================================
# 8. MAIN APPLICATION WORKSPACE (2-COLUMN LAYOUT)
# ==============================================================================
col_left, col_right = st.columns([1.05, 1.15], gap="large")

# ------------------------------------------------------------------------------
# LEFT COLUMN: TOPIC INPUT & GENERATION ENGINE
# ------------------------------------------------------------------------------
with col_left:
    st.subheader("1. Topic & Strategy Engine")

    topic_input = st.text_input(
        "Core Topic or Headline *",
        placeholder="e.g., Why most AI wrappers fail in production—and how to build real workflows",
    )

    context_input = st.text_area(
        "Raw Notes, Bullet Points, or Context (Optional)",
        height=130,
        placeholder="Paste rough thoughts, metrics, code takeaways, or a summary of an article you want transformed...",
    )

    c1, c2 = st.columns(2)
    with c1:
        tone_select = st.selectbox(
            "Tone of Voice",
            [
                "Authoritative & Analytical",
                "Conversational & Authentic",
                "Contrarian & Bold",
                "Story-Driven & Vulnerable",
                "Educational / Step-by-Step",
            ],
        )
        hook_select = st.selectbox(
            "Hook Architecture",
            [
                "Contrarian Statement",
                "Hard Lesson / Mistake",
                "Data / Specific Metric",
                "Curiosity Gap",
                "Actionable Promise",
            ],
        )

    with c2:
        audience_input = st.text_input(
            "Target Audience",
            value="Software Engineers, AI Builders & Founders",
        )
        cta_select = st.selectbox(
            "Call-To-Action (CTA)",
            [
                "Ask a polarizing question for comments",
                "Invite readers to share their experience",
                "Encourage reposting / saving for later",
                "Subtle follow for more engineering insights",
                "No CTA (Pure value drop)",
            ],
        )

    length_mode = st.select_slider(
        "Target Post Depth",
        options=[
            "Concise Punch (600 - 1,000 chars)",
            "Standard Deep-Dive (1,200 - 1,800 chars)",
            "Long-Form Authority (2,200 - 2,900 chars)",
        ],
        value="Standard Deep-Dive (1,200 - 1,800 chars)",
    )

    if st.button("✨ Generate LinkedIn Post", type="primary", use_container_width=True):
        with st.spinner("Crafting native LinkedIn post via Groq..."):
            success, result = generate_linkedin_post(
                api_key=groq_api_key,
                model=model_choice,
                temp=temperature,
                topic=topic_input,
                context=context_input,
                tone=tone_select,
                audience=audience_input,
                hook_style=hook_select,
                cta_style=cta_select,
                length_mode=length_mode,
            )
            if success:
                st.session_state.draft_post = result
                st.toast("Post generated and formatted for LinkedIn!", icon="✅")
            else:
                st.error(result)

    # Saved Drafts / Collections Drawer
    st.divider()
    with st.expander(
        f"📁 Saved Post Collections ({len(st.session_state.saved_collections)})",
        expanded=False,
    ):
        if not st.session_state.saved_collections:
            st.caption("No saved drafts yet. Save a draft from the editor on the right.")
        else:
            for idx, item in enumerate(reversed(st.session_state.saved_collections)):
                real_idx = len(st.session_state.saved_collections) - 1 - idx
                st.markdown(f"**{item['title']}** · _{item['timestamp']}_")
                st.caption(item["content"][:110] + "...")
                b1, b2 = st.columns([1, 1])
                if b1.button("Load Draft", key=f"load_{real_idx}"):
                    st.session_state.draft_post = item["content"]
                    st.rerun()
                if b2.button("Delete", key=f"del_{real_idx}"):
                    st.session_state.saved_collections.pop(real_idx)
                    st.rerun()
                st.markdown("---")


# ------------------------------------------------------------------------------
# RIGHT COLUMN: NATIVE FORMATTING STUDIO, LIVE PREVIEW & ONE-CLICK PUBLISH
# ------------------------------------------------------------------------------
with col_right:
    st.subheader("2. Native Formatting Studio & Live Preview")

    # Quick Unicode Typography Helper Tools
    tool_cols = st.columns([1, 1, 1, 1.3])
    with tool_cols[0]:
        if st.button("Convert **Bold**", help="Converts **text** to Unicode Bold"):
            st.session_state.draft_post = format_for_linkedin_native(
                st.session_state.draft_post
            )
            st.rerun()
    with tool_cols[1]:
        if st.button("Add Hook Break", help="Inserts clean spacing after line 2"):
            lines = st.session_state.draft_post.split("\n")
            if len(lines) > 2:
                st.session_state.draft_post = (
                    "\n".join(lines[:2]) + "\n\n" + "\n".join(lines[2:])
                )
                st.rerun()
    with tool_cols[2]:
        if st.button("Save to Collection"):
            if st.session_state.draft_post.strip():
                st.session_state.saved_collections.append(
                    {
                        "title": topic_input[:40] or "Untitled Draft",
                        "content": st.session_state.draft_post,
                        "timestamp": datetime.now().strftime("%H:%M · %b %d"),
                    }
                )
                st.toast("Saved to collection!", icon="📁")
            else:
                st.warning("Nothing to save.")
    with tool_cols[3]:
        if st.button("Clear Editor"):
            st.session_state.draft_post = ""
            st.rerun()

    # Editable Post Canvas
    edited_post = st.text_area(
        "Post Editor (Supports full 3,000-character LinkedIn posts)",
        value=st.session_state.draft_post,
        height=260,
        placeholder="Your generated LinkedIn post will appear here. You can also write or edit directly...",
        label_visibility="collapsed",
    )
    st.session_state.draft_post = edited_post

    # Live Character & Word Metrics Bar
    char_count = len(edited_post)
    word_count = len(edited_post.split()) if edited_post.strip() else 0
    char_color = "#137333" if char_count <= 3000 else "#c5221f"

    m1, m2, m3 = st.columns(3)
    m1.markdown(
        f"**Characters:** <span style='color:{char_color}; font-weight:700;'>{char_count}</span> / 3,000",
        unsafe_allow_html=True,
    )
    m2.markdown(f"**Words:** {word_count}")
    m3.markdown(
        f"**See More Fold:** {'✅ Above fold' if char_count <= 210 else '🔽 Truncated at ~210 chars'}"
    )

    # Tabs for Live Feed Preview vs Raw Payload Check
    tab_preview, tab_publish = st.tabs(["📱 Native LinkedIn Preview", "🚀 One-Click Publish"])

    with tab_preview:
        initials = "".join(
            [p[0].upper() for p in st.session_state.author_name.split()[:2]]
        ) or "LI"
        preview_body = (
            edited_post.replace("<", "&lt;").replace(">", "&gt;")
            if edited_post.strip()
            else "<span style='color:#888;'>Start typing or generate a post to preview how it renders on the LinkedIn feed...</span>"
        )

        st.markdown(
            f"""
            <div class="li-card">
                <div class="li-header">
                    <div class="li-avatar">{initials}</div>
                    <div>
                        <div class="li-author-name">{st.session_state.author_name}</div>
                        <div class="li-author-sub">{st.session_state.author_headline}</div>
                        <div class="li-author-sub">Just now • 🌐</div>
                    </div>
                </div>
                <div class="li-body">{preview_body}</div>
                <div class="li-footer">
                    <span>👍 Like</span>
                    <span>💬 Comment</span>
                    <span>🔁 Repost</span>
                    <span>✈️ Send</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with tab_publish:
        visibility_choice = st.radio(
            "Post Visibility",
            options=["PUBLIC", "CONNECTIONS"],
            horizontal=True,
            help="PUBLIC makes the post visible to everyone on LinkedIn.",
        )

        publish_disabled = not (li_connected and edited_post.strip() and char_count <= 3000)

        if not li_connected:
            st.info(
                "Configure `LINKEDIN_ACCESS_TOKEN` and `LINKEDIN_PERSON_URN` in the sidebar or `secrets.toml` to enable one-click publishing."
            )

        if st.button(
            "🚀 Publish Directly to LinkedIn",
            type="primary",
            disabled=publish_disabled,
            use_container_width=True,
        ):
            with st.spinner("Publishing post via LinkedIn REST API..."):
                ok, pub_result = publish_to_linkedin(
                    access_token=linkedin_token,
                    person_urn=linkedin_urn,
                    post_text=edited_post,
                    visibility=visibility_choice,
                )
                if ok:
                    st.session_state.last_published_id = pub_result
                    st.toast("Successfully published to LinkedIn!", icon="🎉")
                    st.success(f"**Published!** Post URN: `{pub_result}`")
                    if pub_result.startswith("urn:li:share:") or pub_result.startswith("urn:li:ugcPost:"):
                        st.markdown(
                            f"🔗 [View Post on LinkedIn](https://www.linkedin.com/feed/update/{pub_result}/)"
                        )
                else:
                    st.error(pub_result)