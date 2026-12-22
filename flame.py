#!/usr/bin/env python3
"""
Flame — Desktop AI Coding Agent.
"""

from __future__ import annotations

import hashlib
import html as html_lib
import hmac
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import webview
except ImportError:
    print("Missing dependency: pywebview\nInstall with: pip install pywebview")
    sys.exit(1)

CONFIG_PATH = Path.home() / ".flame_config.json"

DEFAULT_SYSTEM_PROMPT = (
    "You are Flame, a concise, capable coding agent inside the user's local workspace folder. "
    "You have these tools:\n"
    "- write_file(path, content): ALWAYS use this to create or edit files (never use nano/vim/echo).\n"
    "- read_file(path): Read a text file from the workspace.\n"
    "- list_files(path): List files and folders in the workspace.\n"
    "- web_search(query): Search the web and return top results (titles, URLs, snippets).\n""- fetch_webpage(url): Download and read clean text from a webpage URL.\n""- bash(command): Run non-interactive commands (python scripts, tests, dir/ls, git). Never run nano/vim/notepad.\n"
    "- look_at_screen(): Decode the current app window into text showing visible buttons, inputs, coordinates, and where the Flame cursor is.\n"
    "- move_cursor(x, y, label, click): Move your glowing Flame cursor to (x, y) and optionally click.\n"
    "When the task is complete, answer clearly without calling any more tools."
)

OPENAI_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file in the workspace with the given text content. Always prefer this over shell commands for creating or editing files.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative or absolute file path."},
                    "content": {"type": "string", "description": "Full text content to write to the file."},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a text file in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string", "description": "Relative or absolute file path."}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files and folders inside a directory in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string", "description": "Directory path (defaults to workspace root)."}},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web for up-to-date facts, docs, libraries, or answers. Returns titles, URLs, and snippets.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Search query."}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_webpage",
            "description": "Fetch a webpage URL and return its readable text content.",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string", "description": "Full http(s) URL to read."}},
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "look_at_screen",
            "description": "Decode the current Flame window into text: visible UI elements, their types, labels, (x, y) centers, and current Flame cursor position.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "move_cursor",
            "description": "Move the Flame cursor to (x, y) on screen, show a short label, and optionally click the element there.",
            "parameters": {
                "type": "object",
                "properties": {
                    "x": {"type": "integer", "description": "Screen X coordinate inside the window."},
                    "y": {"type": "integer", "description": "Screen Y coordinate inside the window."},
                    "label": {"type": "string", "description": "Short label next to cursor."},
                    "click": {"type": "boolean", "description": "Whether to click the element at (x, y)."},
                },
                "required": ["x", "y"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": "Run a non-interactive shell command in the workspace folder (never nano/vim/notepad).",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        },
    },
]

BASH_TOOL_DESCRIPTION = (
    "Run a shell command in the user's selected workspace directory and return "
    "its exit code, stdout, and stderr."
)

PROVIDERS: Dict[str, Dict[str, Any]] = {
    "llama_server": {
        "name": "llama-server",
        "label": "llama.cpp (llama-server)",
        "kind": "openai",
        "base_url": "http://127.0.0.1:8080/v1",
        "default_model": "local-model",
        "env_key": "LLAMA_API_KEY",
        "key_url": "",
        "key_prefixes": [],
        "local": True,
        "key_optional": True,
    },
    "ollama": {
        "name": "Ollama",
        "label": "Ollama (Local)",
        "kind": "openai",
        "base_url": "http://127.0.0.1:11434/v1",
        "default_model": "qwen2.5-coder:7b",
        "env_key": "OLLAMA_API_KEY",
        "key_url": "",
        "key_prefixes": [],
        "local": True,
        "key_optional": True,
    },
    "lm_studio": {
        "name": "LM Studio",
        "label": "LM Studio (Local)",
        "kind": "openai",
        "base_url": "http://127.0.0.1:1234/v1",
        "default_model": "local-model",
        "env_key": "LM_STUDIO_API_KEY",
        "key_url": "",
        "key_prefixes": [],
        "local": True,
        "key_optional": True,
    },
    "vllm": {
        "name": "vLLM",
        "label": "vLLM (Local)",
        "kind": "openai",
        "base_url": "http://127.0.0.1:8000/v1",
        "default_model": "default",
        "env_key": "VLLM_API_KEY",
        "key_url": "",
        "key_prefixes": [],
        "local": True,
        "key_optional": True,
    },
    "openai": {
        "name": "OpenAI",
        "label": "OpenAI",
        "kind": "openai",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "env_key": "OPENAI_API_KEY",
        "key_url": "https://platform.openai.com/api-keys",
        "key_prefixes": ["sk-proj-", "sk-"],
        "local": False,
        "key_optional": False,
    },
    "anthropic": {
        "name": "Claude",
        "label": "Anthropic (Claude)",
        "kind": "anthropic",
        "base_url": "https://api.anthropic.com/v1",
        "default_model": "claude-sonnet-4-20250514",
        "env_key": "ANTHROPIC_API_KEY",
        "key_url": "https://console.anthropic.com/settings/keys",
        "key_prefixes": ["sk-ant-"],
        "local": False,
        "key_optional": False,
    },
    "gemini": {
        "name": "Google AI",
        "label": "Google AI",
        "kind": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "default_model": "gemini-2.5-flash",
        "env_key": "GEMINI_API_KEY",
        "key_url": "https://aistudio.google.com/app/apikey",
        "key_prefixes": ["AIza"],
        "local": False,
        "key_optional": False,
    },
    "openrouter": {
        "name": "OpenRouter",
        "label": "OpenRouter",
        "kind": "openai",
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "anthropic/claude-sonnet-4",
        "env_key": "OPENROUTER_API_KEY",
        "key_url": "https://openrouter.ai/settings/keys",
        "key_prefixes": ["sk-or-"],
        "local": False,
        "key_optional": False,
    },
    "groq": {
        "name": "Groq",
        "label": "Groq",
        "kind": "openai",
        "base_url": "https://api.groq.com/openai/v1",
        "default_model": "llama-3.3-70b-versatile",
        "env_key": "GROQ_API_KEY",
        "key_url": "https://console.groq.com/keys",
        "key_prefixes": ["gsk_"],
        "local": False,
        "key_optional": False,
    },
    "deepseek": {
        "name": "DeepSeek",
        "label": "DeepSeek",
        "kind": "openai",
        "base_url": "https://api.deepseek.com/v1",
        "default_model": "deepseek-chat",
        "env_key": "DEEPSEEK_API_KEY",
        "key_url": "https://platform.deepseek.com/api_keys",
        "key_prefixes": ["sk-"],
        "local": False,
        "key_optional": False,
    },
    "mistral": {
        "name": "Mistral",
        "label": "Mistral",
        "kind": "openai",
        "base_url": "https://api.mistral.ai/v1",
        "default_model": "mistral-large-latest",
        "env_key": "MISTRAL_API_KEY",
        "key_url": "https://console.mistral.ai/api-keys/",
        "key_prefixes": [],
        "local": False,
        "key_optional": False,
    },
    "xai": {
        "name": "Grok",
        "label": "xAI (Grok)",
        "kind": "openai",
        "base_url": "https://api.x.ai/v1",
        "default_model": "grok-2-latest",
        "env_key": "XAI_API_KEY",
        "key_url": "https://console.x.ai/",
        "key_prefixes": ["xai-"],
        "local": False,
        "key_optional": False,
    },
    "custom": {
        "name": "Custom",
        "label": "Custom Local",
        "kind": "openai",
        "base_url": "http://127.0.0.1:8080/v1",
        "default_model": "default",
        "env_key": "CUSTOM_API_KEY",
        "key_url": "",
        "key_prefixes": [],
        "local": True,
        "key_optional": True,
    },
}


APP_UI = r"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Flame</title>
<style>
  :root {
    --bg: #131314;
    --sidebar: #1e1f20;
    --surface: #1e1f20;
    --surface-2: #282a2c;
    --hover: #303235;
    --text: #e3e3e3;
    --text-2: #c4c7c5;
    --muted: #8e918f;
    --border: rgba(255, 255, 255, 0.08);
    --border-2: rgba(255, 255, 255, 0.14);
    --accent: #a8c7fa;
    --accent-solid: #8ab4f8;
    --accent-bg: rgba(168, 199, 250, 0.14);
    --ok: #81c995;
    --ok-bg: rgba(129, 201, 149, 0.14);
    --warn: #fdd663;
    --warn-bg: rgba(253, 214, 99, 0.14);
    --err: #f28b82;
    --err-bg: rgba(242, 139, 130, 0.14);
    --code-bg: #1a1c1e;
    --grad: linear-gradient(74deg, #fbbf24 0%, #f97316 50%, #ef4444 100%);
    --font: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, Helvetica, Arial, sans-serif;
    --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
    --shadow: 0 12px 38px rgba(0, 0, 0, 0.48);
  }

  [data-theme="light"] {
    --bg: #ffffff;
    --sidebar: #f0f4f9;
    --surface: #f0f4f9;
    --surface-2: #e9eef6;
    --hover: #dde3ea;
    --text: #1f1f1f;
    --text-2: #444746;
    --muted: #747775;
    --border: rgba(0, 0, 0, 0.08);
    --border-2: rgba(0, 0, 0, 0.14);
    --accent: #0b57d0;
    --accent-solid: #0b57d0;
    --accent-bg: rgba(11, 87, 208, 0.1);
    --ok: #137333;
    --ok-bg: rgba(19, 115, 51, 0.1);
    --warn: #b06000;
    --warn-bg: rgba(176, 96, 0, 0.1);
    --err: #b3261e;
    --err-bg: rgba(179, 38, 30, 0.1);
    --code-bg: #f4f6f9;
    --shadow: 0 12px 34px rgba(0, 0, 0, 0.16);
  }

  * { box-sizing: border-box; }
  html, body {
    margin: 0; padding: 0; height: 100%;
    background: var(--bg); color: var(--text);
    font-family: var(--font); font-size: 14.5px; line-height: 1.6;
    overflow: hidden; -webkit-font-smoothing: antialiased;
  }

  /* Auth Gate */
  .auth-screen {
    position: fixed; inset: 0; z-index: 200;
    background: var(--bg);
    display: flex; align-items: center; justify-content: center;
    padding: 20px;
  }
  .auth-screen.hidden { display: none; }
  .auth-card {
    width: 100%; max-width: 420px;
    background: var(--surface);
    border: 1px solid var(--border-2);
    border-radius: 26px;
    padding: 32px 28px 26px;
    box-shadow: var(--shadow);
    display: flex; flex-direction: column; gap: 16px;
  }
  .auth-brand {
    display: flex; align-items: center; gap: 10px; justify-content: center;
  }
  .auth-title {
    font-size: 26px; font-weight: 500; text-align: center; margin: 0;
    letter-spacing: -0.02em;
    background: var(--grad); -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    background-clip: text;
  }
  .auth-sub {
    text-align: center; font-size: 13.5px; color: var(--muted); margin: -6px 0 4px;
  }
  .auth-tabs {
    display: grid; grid-template-columns: 1fr 1fr; gap: 6px;
    background: var(--bg); border-radius: 999px; padding: 4px;
    border: 1px solid var(--border);
  }
  .auth-tab {
    border: none; background: transparent; color: var(--muted);
    font-family: var(--font); font-size: 13px; font-weight: 500;
    padding: 8px; border-radius: 999px; cursor: pointer;
    transition: background 0.15s, color 0.15s;
  }
  .auth-tab.active { background: var(--surface-2); color: var(--text); }
  .auth-divider {
    display: flex; align-items: center; gap: 10px;
    color: var(--muted); font-size: 12px;
  }
  .auth-divider::before, .auth-divider::after {
    content: ""; flex: 1; height: 1px; background: var(--border);
  }
  .auth-err {
    font-size: 12.5px; color: var(--err); background: var(--err-bg);
    padding: 9px 12px; border-radius: 12px; display: none;
  }
  .auth-err.show { display: block; }
  .auth-note {
    font-size: 11.5px; color: var(--muted); text-align: center; line-height: 1.45;
  }

  /* App Shell */
  .app { display: flex; height: 100vh; width: 100vw; }
  .sidebar {
    width: 268px; min-width: 268px; background: var(--sidebar);
    display: flex; flex-direction: column; padding: 12px 12px 14px; gap: 8px;
    transition: width 0.22s ease, min-width 0.22s ease, padding 0.22s ease, opacity 0.18s ease;
    overflow: hidden;
  }
  .sidebar.collapsed { width: 0; min-width: 0; padding-left: 0; padding-right: 0; opacity: 0; pointer-events: none; }

  .icon-btn {
    width: 38px; height: 38px; border-radius: 50%; border: none;
    background: transparent; color: var(--text-2); cursor: pointer;
    display: inline-flex; align-items: center; justify-content: center;
    transition: background 0.15s, color 0.15s; flex-shrink: 0;
  }
  .icon-btn:hover { background: var(--hover); color: var(--text); }
  .icon-btn svg { width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 1.9; stroke-linecap: round; stroke-linejoin: round; }

  .new-chat-btn {
    height: 40px; padding: 0 14px; border-radius: 20px; border: none;
    background: var(--surface-2); color: var(--text); font-family: var(--font);
    font-size: 13.5px; font-weight: 500; display: inline-flex; align-items: center;
    gap: 10px; cursor: pointer; transition: background 0.15s; width: fit-content; margin: 4px 2px 10px;
  }
  .new-chat-btn:hover { background: var(--hover); }
  .new-chat-btn svg { width: 17px; height: 17px; stroke: currentColor; fill: none; stroke-width: 2; }

  .side-scroll { flex: 1; overflow-y: auto; display: flex; flex-direction: column; gap: 14px; padding: 2px; }
  .side-group-title { font-size: 11.5px; font-weight: 600; color: var(--muted); padding: 2px 12px 4px; letter-spacing: 0.02em; }
  .side-item {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    width: 100%; padding: 8px 12px; border-radius: 20px; border: none;
    background: transparent; color: var(--text-2); font-family: var(--font);
    font-size: 13.5px; cursor: pointer; text-align: left; transition: background 0.15s, color 0.15s;
  }
  .side-item:hover { background: var(--hover); color: var(--text); }
  .side-item.active { background: var(--accent-bg); color: var(--accent); font-weight: 500; }
  .side-item-left { display: flex; align-items: center; gap: 9px; min-width: 0; }
  .side-item-left span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

  .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--muted); flex-shrink: 0; }
  .dot.local { background: var(--ok); }
  .dot.ready { background: var(--accent-solid); }
  .dot.pulse { background: var(--accent-solid); animation: pulse 1.2s infinite; }
  .dot.warn { background: var(--warn); }
  @keyframes pulse { 0%,100% { opacity: 1; } 50% { opacity: 0.35; } }

  .side-footer { border-top: 1px solid var(--border); padding-top: 10px; display: flex; flex-direction: column; gap: 4px; }
  .side-meta { display: flex; align-items: center; justify-content: space-between; padding: 6px 12px; font-size: 12px; color: var(--muted); }
  .account-row {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    padding: 8px 10px; border-radius: 16px; background: var(--surface-2); margin-top: 4px;
  }
  .account-info { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .avatar {
    width: 28px; height: 28px; border-radius: 50%; background: var(--accent-bg);
    color: var(--accent); font-size: 12px; font-weight: 700;
    display: flex; align-items: center; justify-content: center; flex-shrink: 0;
  }
  .account-email { font-size: 12px; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

  .switch { position: relative; width: 34px; height: 19px; display: inline-block; flex-shrink: 0; }
  .switch input { opacity: 0; width: 0; height: 0; }
  .slider { position: absolute; inset: 0; background: var(--hover); border-radius: 999px; cursor: pointer; transition: background 0.18s; }
  .slider::before { content: ""; position: absolute; width: 13px; height: 13px; left: 3px; top: 3px; border-radius: 50%; background: #fff; transition: transform 0.18s; }
  .switch input:checked + .slider { background: #4285f4; }
  .switch input:checked + .slider::before { transform: translateX(15px); }

  /* Main Area */
  .main { flex: 1; display: flex; flex-direction: column; min-width: 0; position: relative; }
  .topbar { height: 60px; padding: 0 16px; display: flex; align-items: center; justify-content: space-between; flex-shrink: 0; gap: 10px; }
  .topbar-left { display: flex; align-items: center; gap: 6px; min-width: 0; }
  .wordmark { font-size: 19px; font-weight: 500; letter-spacing: -0.02em; color: var(--text); padding: 0 6px; user-select: none; }
  .model-trigger {
    height: 36px; padding: 0 12px 0 14px; border-radius: 18px;
    border: 1px solid var(--border); background: var(--surface); color: var(--text);
    font-family: var(--font); font-size: 13px; font-weight: 500;
    display: inline-flex; align-items: center; gap: 7px; cursor: pointer;
    transition: background 0.15s; max-width: 280px;
  }
  .model-trigger:hover { background: var(--surface-2); }
  .model-trigger span.lbl { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .topbar-right { display: flex; align-items: center; gap: 6px; }

  .chip {
    height: 32px; padding: 0 12px; border-radius: 999px;
    border: 1px solid var(--border); background: transparent; color: var(--text-2);
    font-size: 12.5px; display: inline-flex; align-items: center; gap: 7px;
    cursor: pointer; white-space: nowrap; max-width: 220px;
  }
  .chip:hover { background: var(--surface); }
  .chip span.path { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: var(--mono); font-size: 11.5px; }

  /* Toast Banner for auto-captured API key */
  .toast {
    position: fixed; top: 68px; right: 20px; z-index: 150;
    background: var(--surface-2); border: 1px solid var(--border-2);
    border-radius: 16px; padding: 12px 16px; box-shadow: var(--shadow);
    display: none; align-items: center; gap: 10px; max-width: 360px;
    font-size: 13px;
  }
  .toast.show { display: flex; }

  /* Stream */
  .stream { flex: 1; overflow-y: auto; padding: 8px 20px 24px; scroll-behavior: smooth; }
  .stream-inner { max-width: 760px; margin: 0 auto; display: flex; flex-direction: column; gap: 20px; }

  .hero {
    min-height: calc(100vh - 230px);
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    text-align: center; padding: 20px 10px 40px;
  }
  .hero-title {
    font-size: 40px; font-weight: 500; letter-spacing: -0.03em; line-height: 1.18;
    margin: 0 0 10px;
    background: var(--grad); -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    background-clip: text;
  }
  .hero-sub { color: var(--muted); font-size: 15px; margin: 0 0 24px; max-width: 500px; }
  .starter-row { display: flex; flex-wrap: wrap; justify-content: center; gap: 10px; max-width: 680px; }
  .starter-pill {
    border: 1px solid var(--border); background: var(--surface); color: var(--text-2);
    border-radius: 22px; padding: 10px 16px; font-family: var(--font); font-size: 13.5px;
    cursor: pointer; transition: background 0.15s, border-color 0.15s, color 0.15s;
  }
  .starter-pill:hover { background: var(--surface-2); border-color: var(--border-2); color: var(--text); }

  /* Local exe reminder banner inside chat */
  .exe-banner {
    display: none; max-width: 760px; margin: 0 auto 8px;
    background: var(--surface); border: 1px solid var(--border-2);
    border-radius: 16px; padding: 10px 14px;
    align-items: center; justify-content: space-between; gap: 12px;
    font-size: 13px; color: var(--text-2);
  }
  .exe-banner.show { display: flex; }

  .msg-user { display: flex; justify-content: flex-end; }
  .msg-user .bubble {
    background: var(--surface-2); color: var(--text); padding: 12px 18px;
    border-radius: 22px 22px 6px 22px; max-width: 82%; white-space: pre-wrap; word-break: break-word; line-height: 1.55;
  }
  .msg-assistant { display: flex; align-items: flex-start; gap: 14px; }
  .sparkle-avatar { width: 28px; height: 28px; flex-shrink: 0; margin-top: 2px; display: flex; align-items: center; justify-content: center; }
  .msg-assistant .content { flex: 1; min-width: 0; color: var(--text); white-space: pre-wrap; word-break: break-word; line-height: 1.65; }
  .content code { font-family: var(--mono); font-size: 13px; background: var(--code-bg); padding: 2px 6px; border-radius: 6px; }
  .content pre { background: var(--code-bg); border: 1px solid var(--border); padding: 12px 14px; border-radius: 14px; overflow-x: auto; margin: 10px 0; }
  .content pre code { background: transparent; padding: 0; font-size: 12.5px; }

  .msg-error {
    display: flex; align-items: flex-start; gap: 10px; padding: 12px 16px;
    border-radius: 16px; background: var(--err-bg); color: var(--err); font-size: 13.5px; line-height: 1.5;
  }

  .tool-wrap { margin-left: 42px; border: 1px solid var(--border); background: var(--surface); border-radius: 16px; overflow: hidden; }
  .tool-top { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 9px 14px; cursor: pointer; user-select: none; }
  .tool-top:hover { background: var(--surface-2); }
  .tool-cmd-preview { font-family: var(--mono); font-size: 12.5px; color: var(--text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .tool-badge { font-size: 11.5px; font-weight: 500; padding: 2px 9px; border-radius: 999px; white-space: nowrap; flex-shrink: 0; }
  .b-run { background: var(--accent-bg); color: var(--accent); }
  .b-ok { background: var(--ok-bg); color: var(--ok); }
  .b-err { background: var(--err-bg); color: var(--err); }
  .b-wait { background: var(--warn-bg); color: var(--warn); }

  .tool-approval {
    display: none; align-items: center; justify-content: space-between; gap: 10px;
    padding: 9px 14px; background: var(--warn-bg); color: var(--warn); font-size: 13px; border-top: 1px solid var(--border);
  }
  .tool-body {
    display: none; border-top: 1px solid var(--border); background: var(--code-bg);
    padding: 12px 14px; font-family: var(--mono); font-size: 12px; color: var(--text-2);
    white-space: pre-wrap; word-break: break-word; max-height: 280px; overflow-y: auto;
  }
  .tool-wrap.open .tool-body { display: block; }
  .tool-body.is-err { color: var(--err); }

  .composer-area { padding: 6px 20px 14px; flex-shrink: 0; }
  .composer-box {
    max-width: 760px; margin: 0 auto; background: var(--surface);
    border: 1px solid var(--border); border-radius: 28px;
    padding: 10px 12px 10px 14px; display: flex; flex-direction: column; gap: 6px;
    box-shadow: 0 4px 20px rgba(0, 0, 0, 0.22);
  }
  .composer-box:focus-within { border-color: var(--border-2); }
  .composer-box textarea {
    width: 100%; border: none; outline: none; background: transparent; color: var(--text);
    font-family: var(--font); font-size: 15px; line-height: 1.5; resize: none; min-height: 26px; max-height: 180px; padding: 4px 6px;
  }
  .composer-box textarea::placeholder { color: var(--muted); }
  .composer-bar { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .composer-tools { display: flex; align-items: center; gap: 4px; }
  .send-btn {
    width: 36px; height: 36px; border-radius: 50%; border: none;
    background: var(--text); color: var(--bg); cursor: pointer;
    display: inline-flex; align-items: center; justify-content: center;
  }
  .send-btn.stop { background: var(--err); color: #131314; }
  .send-btn svg { width: 18px; height: 18px; }
  .composer-caption { max-width: 760px; margin: 7px auto 0; text-align: center; font-size: 11.5px; color: var(--muted); }

  /* Popover */
  .popover {
    position: fixed; top: 56px; left: 160px; width: 310px;
    background: var(--surface); border: 1px solid var(--border-2); border-radius: 18px;
    box-shadow: var(--shadow); padding: 14px; display: none; flex-direction: column; gap: 10px; z-index: 60;
  }
  .popover.open { display: flex; }
  .pop-label { font-size: 11.5px; font-weight: 600; color: var(--muted); padding: 0 2px; }

  input[type="text"], input[type="email"], input[type="password"], input[type="number"], select, textarea.field-ta {
    width: 100%; background: var(--bg); border: 1px solid var(--border-2); color: var(--text);
    border-radius: 12px; padding: 10px 13px; font-family: var(--font); font-size: 13.5px; outline: none;
  }
  input:focus, select:focus, textarea.field-ta:focus { border-color: var(--accent-solid); }
  .mono { font-family: var(--mono) !important; font-size: 12.5px !important; }

  .pill-btn {
    border: 1px solid var(--border-2); background: var(--surface-2); color: var(--text);
    border-radius: 999px; padding: 8px 16px; font-family: var(--font); font-size: 13px; font-weight: 500;
    cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 7px;
    transition: background 0.15s;
  }
  .pill-btn:hover { background: var(--hover); }
  .pill-btn.primary { background: var(--accent-solid); border-color: var(--accent-solid); color: #062e6f; font-weight: 600; }
  .pill-btn.primary:hover { filter: brightness(1.06); }
  .pill-btn.block { width: 100%; }
  .pill-btn.sm { padding: 5px 12px; font-size: 12px; }
  .pill-btn.danger { background: var(--err-bg); border-color: transparent; color: var(--err); }
  .pill-btn.ok { background: var(--ok-bg); border-color: transparent; color: var(--ok); }

  /* Modal */
  .modal-backdrop {
    position: fixed; inset: 0; background: rgba(0, 0, 0, 0.62);
    display: none; align-items: center; justify-content: center; z-index: 100; padding: 18px;
  }
  .modal-backdrop.open { display: flex; }
  .modal {
    width: 100%; max-width: 700px; max-height: 85vh;
    background: var(--surface); border: 1px solid var(--border-2); border-radius: 24px;
    box-shadow: var(--shadow); display: flex; flex-direction: column; overflow: hidden;
  }
  .modal-head { padding: 18px 22px 10px; display: flex; align-items: center; justify-content: space-between; }
  .modal-head h2 { margin: 0; font-size: 18px; font-weight: 500; }
  .modal-tabs { display: flex; gap: 6px; padding: 0 22px 12px; border-bottom: 1px solid var(--border); }
  .seg-tab {
    border: none; background: transparent; color: var(--muted); font-family: var(--font);
    font-size: 13px; font-weight: 500; padding: 7px 14px; border-radius: 999px; cursor: pointer;
  }
  .seg-tab:hover { background: var(--hover); color: var(--text); }
  .seg-tab.active { background: var(--accent-bg); color: var(--accent); }
  .modal-body { padding: 16px 22px; overflow-y: auto; display: flex; flex-direction: column; gap: 12px; }
  .prov-card {
    background: var(--bg); border: 1px solid var(--border); border-radius: 16px;
    padding: 14px 16px; display: flex; flex-direction: column; gap: 10px;
  }
  .prov-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .prov-title { font-weight: 500; font-size: 14px; display: flex; align-items: center; gap: 8px; }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .exe-row { display: flex; gap: 8px; align-items: center; }
  .field-lbl { font-size: 11.5px; color: var(--muted); margin-bottom: 4px; display: block; }
  .modal-foot { padding: 14px 22px; border-top: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .status-txt { font-size: 12px; color: var(--muted); }
  .status-txt.ok { color: var(--ok); }
  .status-txt.err { color: var(--err); }

  @media (max-width: 760px) {
    .sidebar { position: fixed; left: 0; top: 0; bottom: 0; z-index: 50; box-shadow: var(--shadow); }
    .hero-title { font-size: 30px; }
    .grid2 { grid-template-columns: 1fr; }
    .chip.workspace-chip { display: none; }
    .tool-wrap { margin-left: 0; }
  }

  /* Image generation animation card */
  .img-gen-card {
    margin-left: 42px;
    border-radius: 20px;
    overflow: hidden;
    border: 1px solid var(--border-2);
    background: var(--surface);
    max-width: 440px;
  }
  .img-gen-stage {
    position: relative;
    height: 250px;
    background: radial-gradient(circle at 25% 30%, rgba(249,115,22,0.28), transparent 55%),
                radial-gradient(circle at 75% 70%, rgba(250,204,21,0.22), transparent 55%),
                #161214;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 10px;
  }
  .img-gen-stage::before {
    content: "";
    position: absolute;
    inset: -40%;
    background: conic-gradient(from 0deg, transparent 0%, rgba(249,115,22,0.38) 20%, rgba(253,224,71,0.28) 38%, transparent 55%);
    animation: flameSpin 4.2s linear infinite;
  }
  .img-gen-stage::after {
    content: "";
    position: absolute;
    inset: 0;
    background: linear-gradient(110deg, transparent 25%, rgba(255,255,255,0.09) 48%, transparent 72%);
    background-size: 220% 100%;
    animation: imgShimmer 1.9s ease-in-out infinite;
  }
  .img-gen-stage.done::before,
  .img-gen-stage.done::after { display: none; }
  .img-gen-orb {
    position: relative; z-index: 2;
    width: 58px; height: 58px; border-radius: 50%;
    background: radial-gradient(circle, #fef08a 0%, #f97316 55%, rgba(220,38,38,0.1) 100%);
    box-shadow: 0 0 38px rgba(249,115,22,0.75);
    animation: orbPulse 1.6s ease-in-out infinite;
    display: flex; align-items: center; justify-content: center;
  }
  .img-gen-label {
    position: relative; z-index: 2;
    font-size: 13px; font-weight: 500; color: #fde68a; letter-spacing: 0.01em;
  }
  .img-gen-bar {
    position: relative; z-index: 2;
    width: 170px; height: 4px; border-radius: 999px;
    background: rgba(255,255,255,0.14); overflow: hidden;
  }
  .img-gen-bar span {
    display: block; height: 100%; width: 42%; border-radius: 999px;
    background: linear-gradient(90deg, #fde047, #f97316, #ef4444);
    animation: barSlide 1.4s ease-in-out infinite;
  }
  .img-gen-meta {
    padding: 10px 14px; font-size: 12px; color: var(--muted);
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
  }
  .img-gen-stage img {
    width: 100%; height: 100%; object-fit: cover; position: relative; z-index: 2;
    animation: imgReveal 0.45s ease-out;
  }
  @keyframes flameSpin { to { transform: rotate(360deg); } }
  @keyframes imgShimmer { 0% { background-position: 200% 0; } 100% { background-position: -200% 0; } }
  @keyframes orbPulse { 0%,100% { transform: scale(0.92); opacity: 0.85; } 50% { transform: scale(1.1); opacity: 1; } }
  @keyframes barSlide { 0% { transform: translateX(-100%); } 100% { transform: translateX(260%); } }
  @keyframes imgReveal { from { opacity: 0; transform: scale(1.03); filter: blur(8px); } to { opacity: 1; transform: scale(1); filter: blur(0); } }

  /* Slash command autocomplete menu */
  .cmd-menu {
    position: fixed;
    display: none;
    flex-direction: column;
    gap: 2px;
    width: 300px;
    max-width: calc(100vw - 32px);
    background: var(--surface);
    border: 1px solid var(--border-2);
    border-radius: 18px;
    padding: 8px;
    box-shadow: var(--shadow);
    z-index: 90;
  }
  .cmd-menu.open { display: flex; }
  .cmd-item {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    border: none; background: transparent; color: var(--text);
    font-family: var(--font); font-size: 13px; text-align: left;
    padding: 8px 12px; border-radius: 12px; cursor: pointer;
  }
  .cmd-item:hover, .cmd-item.active { background: var(--surface-2); }
  .cmd-item code { font-family: var(--mono); font-size: 12px; color: #fb923c; }
  .cmd-item span { font-size: 11.5px; color: var(--muted); white-space: nowrap; }

  /* Agent's own animated cursor */
  .agent-cursor {
    position: fixed;
    left: 50vw; top: 50vh;
    z-index: 999;
    pointer-events: none;
    display: flex;
    align-items: flex-start;
    gap: 6px;
    opacity: 0;
    transform: translate(-4px, -4px) scale(0.92);
    transition: left 0.55s cubic-bezier(0.22, 1, 0.36, 1),
                top 0.55s cubic-bezier(0.22, 1, 0.36, 1),
                opacity 0.25s ease,
                transform 0.2s ease;
  }
  .agent-cursor.active { opacity: 1; transform: translate(-4px, -4px) scale(1); }
  .agent-cursor.click { transform: translate(-4px, -4px) scale(0.84); }
  .agent-cursor-tag {
    margin-top: 14px;
    padding: 3px 9px;
    border-radius: 999px;
    background: linear-gradient(90deg, #f97316, #ef4444);
    color: #fff;
    font-size: 11px;
    font-weight: 600;
    box-shadow: 0 4px 16px rgba(249, 115, 22, 0.5);
    white-space: nowrap;
  }


  /* Saved Chats section */
  .chat-item {
    display: flex; align-items: center; justify-content: space-between; gap: 6px;
    width: 100%; padding: 7px 10px 7px 12px; border-radius: 16px; border: none;
    background: transparent; color: var(--text-2); font-family: var(--font);
    font-size: 13px; cursor: pointer; text-align: left;
    transition: background 0.15s, color 0.15s;
  }
  .chat-item:hover { background: var(--hover); color: var(--text); }
  .chat-item.active { background: var(--surface-2); color: var(--text); font-weight: 500; }
  .chat-item-title { flex: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .chat-del {
    opacity: 0; border: none; background: transparent; color: var(--muted);
    cursor: pointer; border-radius: 50%; width: 22px; height: 22px;
    display: inline-flex; align-items: center; justify-content: center;
    font-size: 14px; line-height: 1; flex-shrink: 0;
  }
  .chat-item:hover .chat-del { opacity: 1; }
  .chat-del:hover { background: var(--err-bg); color: var(--err); }
  .chats-empty { font-size: 12px; color: var(--muted); padding: 4px 12px; }

</style>
</head>
<body>

<!-- Required Sign In / Sign Up Screen -->
<div class="auth-screen" id="authScreen">
  <div class="auth-card">
    <div class="auth-brand">
      <svg width="28" height="28" viewBox="0 0 28 28" fill="none"><defs><linearGradient id="ag" x1="14" y1="2" x2="14" y2="26" gradientUnits="userSpaceOnUse"><stop stop-color="#fde047"/><stop offset="0.45" stop-color="#f97316"/><stop offset="1" stop-color="#dc2626"/></linearGradient></defs><path d="M14.6 2.5C15.1 6.4 13.4 9.1 11.4 11.2C9.6 13.1 8 15.1 8 18C8 21.8 10.9 25 14.5 25C18.4 25 21.5 21.9 21.5 17.8C21.5 14.2 19.6 11.5 17.8 9.7C17.4 11.6 16.5 12.8 15.4 13.4C16.2 10 16 6.1 14.6 2.5Z" fill="url(#ag)"/><path d="M14.4 14.4C12.8 16 11.8 17.5 11.8 19.3C11.8 21 13 22.3 14.5 22.3C16.1 22.3 17.3 21 17.3 19.2C17.3 17.3 16 15.7 14.4 14.4Z" fill="#fef08a" fill-opacity="0.88"/></svg>
      <span style="font-size:20px;font-weight:500;">Flame</span>
    </div>
    <h1 class="auth-title">Welcome</h1>
    <p class="auth-sub">Sign in or create an account to get started and connect your API key.</p>

    <div>
      <label class="field-lbl">Provider for automatic key setup</label>
      <select id="authProviderSelect">
        <option value="openai">OpenAI</option>
        <option value="anthropic">Anthropic (Claude)</option>
        <option value="gemini">Google AI</option>
        <option value="openrouter">OpenRouter</option>
        <option value="groq">Groq</option>
        <option value="deepseek">DeepSeek</option>
        <option value="mistral">Mistral</option>
        <option value="xai">xAI (Grok)</option>
        <option value="llama_server">Local (llama-server .exe)</option>
      </select>
    </div>

    <button class="pill-btn primary block" id="browserAuthBtn">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>
      <span>Continue with browser</span>
    </button>

    <div class="auth-divider">or use email</div>

    <div class="auth-tabs">
      <button class="auth-tab active" data-authmode="signin">Sign in</button>
      <button class="auth-tab" data-authmode="signup">Sign up</button>
    </div>

    <div class="auth-err" id="authErr"></div>

    <div style="display:flex; flex-direction:column; gap:10px;">
      <input type="email" id="authEmail" placeholder="Email address" autocomplete="email" />
      <input type="password" id="authPassword" placeholder="Password" autocomplete="current-password" />
      <button class="pill-btn block" id="emailAuthBtn">Sign in with email</button>
    </div>

    <div class="auth-note">
      After signing in, Flame opens your selected provider in your browser so you can grab a key. Copy the key and it's saved automatically.
    </div>
  </div>
</div>

<!-- Key-detected Toast -->
<div class="toast" id="toast">
  <span class="dot local"></span>
  <span id="toastText">API key captured and saved.</span>
</div>


<!-- Agent's own cursor -->
<div class="agent-cursor" id="agentCursor">
  <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
    <path d="M4 3L11.2 20L13.7 13.7L20 11.2L4 3Z" fill="#f97316" stroke="#fff7ed" stroke-width="1.6" stroke-linejoin="round"/>
  </svg>
  <span class="agent-cursor-tag" id="agentCursorTag">Flame</span>
</div>

<!-- Slash command autocomplete -->
<div class="cmd-menu" id="cmdMenu"></div>

<!-- Main App -->
<div class="app">
  <aside class="sidebar" id="sidebar">
    <div style="display:flex; align-items:center; justify-content:space-between;">
      <button class="icon-btn" id="collapseBtn" title="Toggle sidebar">
        <svg viewBox="0 0 24 24"><line x1="4" y1="7" x2="20" y2="7"/><line x1="4" y1="12" x2="20" y2="12"/><line x1="4" y1="17" x2="20" y2="17"/></svg>
      </button>
    </div>

    <button class="new-chat-btn" id="newChatBtn">
      <svg viewBox="0 0 24 24"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
      <span>New chat</span>
    </button>

    <div class="side-scroll">
      <div>
        <div class="side-group-title">Chats</div>
        <div id="chatsList"></div>
      </div>
      <div>
        <div class="side-group-title">Local (auto-detect)</div>
        <div id="localList"></div>
      </div>
      <div>
        <div class="side-group-title">Cloud accounts</div>
        <div id="cloudList"></div>
      </div>
    </div>

    <div class="side-footer">
      <div class="side-meta">
        <span>Ask before running bash</span>
        <label class="switch">
          <input type="checkbox" id="confirmToggle" checked />
          <span class="slider"></span>
        </label>
      </div>
      <button class="side-item" id="openSettingsBtn">
        <span class="side-item-left">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09c-.66 0-1.25.4-1.51 1z"/></svg>
          <span>Settings &amp; keys</span>
        </span>
      </button>
      <div class="account-row">
        <div class="account-info">
          <div class="avatar" id="accountAvatar">U</div>
          <span class="account-email" id="accountEmail">Not signed in</span>
        </div>
        <button class="pill-btn sm" id="signOutBtn">Out</button>
      </div>
    </div>
  </aside>

  <main class="main">
    <header class="topbar">
      <div class="topbar-left">
        <button class="icon-btn" id="expandBtn" title="Open sidebar" style="display:none;">
          <svg viewBox="0 0 24 24"><line x1="4" y1="7" x2="20" y2="7"/><line x1="4" y1="12" x2="20" y2="12"/><line x1="4" y1="17" x2="20" y2="17"/></svg>
        </button>
        <span class="wordmark">Flame</span>
        <button class="model-trigger" id="modelTrigger">
          <span class="dot local" id="activeDot"></span>
          <span class="lbl" id="activeModelLabel">llama-server · local-model</span>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"/></svg>
        </button>
      </div>

      <div class="topbar-right">
        <button class="chip" id="getKeyTopBtn" title="Open browser to grab API key">Get API key</button>
        <button class="chip workspace-chip" id="pickFolderTopBtn" title="Change workspace folder">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>
          <span class="path" id="workspaceLabel">.</span>
        </button>
        <button class="icon-btn" id="themeBtn" title="Switch theme">
          <svg viewBox="0 0 24 24"><path d="M21 12.79A9 9 0 1 1 11.21 3a7 7 0 0 0 9.79 9.79z"/></svg>
        </button>
      </div>
    </header>

    <div class="exe-banner" id="exeBanner">
      <span id="exeBannerText">Searching for <code>llama.exe</code> / <code>llama-server.exe</code>…</span>
      <div style="display:flex; gap:8px; flex-shrink:0;">
        <button class="pill-btn sm" id="scanExeBannerBtn">Auto-detect</button>
        <button class="pill-btn sm primary" id="pickExeBannerBtn">Select .exe</button>
        <button class="pill-btn sm" id="launchExeBannerBtn" style="display:none;">Launch</button>
      </div>
    </div>

    <section class="stream" id="stream">
      <div class="stream-inner" id="streamInner">
        <div class="hero" id="hero">
          <h1 class="hero-title">Hello, what should we build?</h1>
          <p class="hero-sub">Run a coding loop in your workspace with one <code>bash</code> tool, using your account key or a local <code>.exe</code>.</p>
          <div class="starter-row">
            <button class="starter-pill" data-prompt="List the files in this folder and summarize what this project does.">Inspect workspace</button>
            <button class="starter-pill" data-prompt="Find any bugs in the Python scripts in this folder, fix them, and run them to verify.">Find &amp; fix a bug</button>
            <button class="starter-pill" data-prompt="/image glowing sunset over mountains with warm embers">Generate an image</button>
            <button class="starter-pill" data-prompt="/help">Show commands</button>
          </div>
        </div>
      </div>
    </section>

    <footer class="composer-area">
      <div class="composer-box">
        <textarea id="promptInput" rows="1" placeholder="Ask Flame"></textarea>
        <div class="composer-bar">
          <div class="composer-tools">
            <button class="icon-btn" id="pickFolderBtn" title="Choose workspace folder" style="width:34px;height:34px;">
              <svg viewBox="0 0 24 24"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
            </button>
            <span id="statusChip" style="font-size:12px; color:var(--muted); padding-left:4px;">Ready</span>
          </div>
          <button class="send-btn" id="sendBtn" title="Send">
            <svg id="sendIcon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="19" x2="12" y2="5"/><polyline points="5 12 12 5 19 12"/></svg>
          </button>
        </div>
      </div>
      <div class="composer-caption">Commands run inside your selected workspace folder · Keep approval on for unfamiliar tasks</div>
    </footer>
  </main>
</div>


<!-- Multi-match llama executable chooser modal -->
<div class="modal-backdrop" id="exeChooserModal">
  <div class="modal" style="max-width:540px;">
    <div class="modal-head">
      <h2>Choose your llama executable</h2>
    </div>
    <div class="modal-body" id="exeChooserList" style="padding-top:4px;"></div>
    <div class="modal-foot">
      <span class="status-txt">Your choice will be saved permanently. You can change it anytime in Settings.</span>
      <button class="pill-btn sm" id="exeChooserBrowseBtn">Browse…</button>
    </div>
  </div>
</div>

<!-- Quick Model Popover -->
<div class="popover" id="modelPopover">
  <div>
    <div class="pop-label">Provider</div>
    <select id="popProviderSelect" style="margin-top:4px;"></select>
  </div>
  <div>
    <div class="pop-label">Model</div>
    <input type="text" id="popModelInput" list="modelDatalist" class="mono" style="margin-top:4px;" placeholder="e.g. local-model" />
    <datalist id="modelDatalist"></datalist>
  </div>
  <div id="popExeWrap" style="display:none;">
    <div class="pop-label">Local executable (.exe)</div>
    <div class="exe-row" style="margin-top:4px;">
      <input type="text" id="popExeInput" class="mono" placeholder="Required for local" readonly />
      <button class="pill-btn sm" id="popPickExeBtn">Browse</button>
    </div>
  </div>
  <div style="display:flex; gap:8px; justify-content:space-between;">
    <button class="pill-btn sm" id="popDetectBtn" style="flex:1;">Ping / Detect</button>
    <button class="pill-btn sm primary" id="popApplyBtn">Done</button>
  </div>
</div>

<!-- Settings Modal -->
<div class="modal-backdrop" id="settingsModal">
  <div class="modal">
    <div class="modal-head">
      <h2>Settings &amp; API keys</h2>
      <button class="icon-btn" id="closeSettingsBtn" title="Close">
        <svg viewBox="0 0 24 24"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
      </button>
    </div>
    <div class="modal-tabs">
      <button class="seg-tab active" data-tab="local">Local</button>
      <button class="seg-tab" data-tab="cloud">Cloud API keys</button>
      <button class="seg-tab" data-tab="loop">Agent loop</button>
    </div>
    <div class="modal-body" id="modalBody"></div>
    <div class="modal-foot">
      <span class="status-txt" id="settingsStatus">Saved locally to ~/.flame_config.json</span>
      <div style="display:flex; gap:8px;">
        <button class="pill-btn" id="cancelSettingsBtn">Cancel</button>
        <button class="pill-btn primary" id="saveSettingsBtn">Save</button>
      </div>
    </div>
  </div>
</div>

<script>
(() => {
  const DEFAULT_PROVIDERS = {
    llama_server: { name: "llama-server", label: "llama.cpp (llama-server)", kind: "openai", base_url: "http://127.0.0.1:8080/v1", default_model: "local-model", env_key: "LLAMA_API_KEY", key_url: "", local: true, key_optional: true },
    ollama: { name: "Ollama", label: "Ollama (Local)", kind: "openai", base_url: "http://127.0.0.1:11434/v1", default_model: "qwen2.5-coder:7b", env_key: "OLLAMA_API_KEY", key_url: "", local: true, key_optional: true },
    lm_studio: { name: "LM Studio", label: "LM Studio (Local)", kind: "openai", base_url: "http://127.0.0.1:1234/v1", default_model: "local-model", env_key: "LM_STUDIO_API_KEY", key_url: "", local: true, key_optional: true },
    vllm: { name: "vLLM", label: "vLLM (Local)", kind: "openai", base_url: "http://127.0.0.1:8000/v1", default_model: "default", env_key: "VLLM_API_KEY", key_url: "", local: true, key_optional: true },
    openai: { name: "OpenAI", label: "OpenAI", kind: "openai", base_url: "https://api.openai.com/v1", default_model: "gpt-4o-mini", env_key: "OPENAI_API_KEY", key_url: "https://platform.openai.com/api-keys", local: false, key_optional: false },
    anthropic: { name: "Claude", label: "Anthropic (Claude)", kind: "anthropic", base_url: "https://api.anthropic.com/v1", default_model: "claude-sonnet-4-20250514", env_key: "ANTHROPIC_API_KEY", key_url: "https://console.anthropic.com/settings/keys", local: false, key_optional: false },
    gemini: { name: "Google AI", label: "Google AI", kind: "gemini", base_url: "https://generativelanguage.googleapis.com/v1beta", default_model: "gemini-2.5-flash", env_key: "GEMINI_API_KEY", key_url: "https://aistudio.google.com/app/apikey", local: false, key_optional: false },
    openrouter: { name: "OpenRouter", label: "OpenRouter", kind: "openai", base_url: "https://openrouter.ai/api/v1", default_model: "anthropic/claude-sonnet-4", env_key: "OPENROUTER_API_KEY", key_url: "https://openrouter.ai/settings/keys", local: false, key_optional: false },
    groq: { name: "Groq", label: "Groq", kind: "openai", base_url: "https://api.groq.com/openai/v1", default_model: "llama-3.3-70b-versatile", env_key: "GROQ_API_KEY", key_url: "https://console.groq.com/keys", local: false, key_optional: false },
    deepseek: { name: "DeepSeek", label: "DeepSeek", kind: "openai", base_url: "https://api.deepseek.com/v1", default_model: "deepseek-chat", env_key: "DEEPSEEK_API_KEY", key_url: "https://platform.deepseek.com/api_keys", local: false, key_optional: false },
    mistral: { name: "Mistral", label: "Mistral", kind: "openai", base_url: "https://api.mistral.ai/v1", default_model: "mistral-large-latest", env_key: "MISTRAL_API_KEY", key_url: "https://console.mistral.ai/api-keys/", local: false, key_optional: false },
    xai: { name: "Grok", label: "xAI (Grok)", kind: "openai", base_url: "https://api.x.ai/v1", default_model: "grok-2-latest", env_key: "XAI_API_KEY", key_url: "https://console.x.ai/", local: false, key_optional: false },
    custom: { name: "Custom", label: "Custom Local", kind: "openai", base_url: "http://127.0.0.1:8080/v1", default_model: "default", env_key: "CUSTOM_API_KEY", key_url: "", local: true, key_optional: true }
  };

  const SPARKLE_SVG = `<svg width="24" height="24" viewBox="0 0 28 28" fill="none"><defs><linearGradient id="fg" x1="14" y1="2" x2="14" y2="26" gradientUnits="userSpaceOnUse"><stop stop-color="#fde047"/><stop offset="0.45" stop-color="#f97316"/><stop offset="1" stop-color="#dc2626"/></linearGradient></defs><path d="M14.6 2.5C15.1 6.4 13.4 9.1 11.4 11.2C9.6 13.1 8 15.1 8 18C8 21.8 10.9 25 14.5 25C18.4 25 21.5 21.9 21.5 17.8C21.5 14.2 19.6 11.5 17.8 9.7C17.4 11.6 16.5 12.8 15.4 13.4C16.2 10 16 6.1 14.6 2.5Z" fill="url(#fg)"/><path d="M14.4 14.4C12.8 16 11.8 17.5 11.8 19.3C11.8 21 13 22.3 14.5 22.3C16.1 22.3 17.3 21 17.3 19.2C17.3 17.3 16 15.7 14.4 14.4Z" fill="#fef08a" fill-opacity="0.88"/></svg>`;
  const SEND_SVG = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="19" x2="12" y2="5"/><polyline points="5 12 12 5 19 12"/></svg>`;
  const STOP_SVG = `<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="6" width="12" height="12" rx="2.5"/></svg>`;

  const state = {
    connected: false,
    running: false,
    authMode: "signin",
    account: null,
    providers: DEFAULT_PROVIDERS,
    envKeys: {},
    config: {
      provider: "openai",
      workspace: ".",
      confirm_commands: true,
      max_steps: 15,
      timeout_sec: 60,
      system_prompt: "You are a concise coding agent with one tool: bash.",
      api_keys: {},
      exe_paths: {},
      exe_args: {},
      base_urls: Object.fromEntries(Object.entries(DEFAULT_PROVIDERS).map(([k, v]) => [k, v.base_url])),
      models: Object.fromEntries(Object.entries(DEFAULT_PROVIDERS).map(([k, v]) => [k, v.default_model])),
    },
    activeTab: "local",
    toolCards: {},
    chats: [],
    activeChatId: null,
  };

  const el = (id) => document.getElementById(id);
  const authScreen = el("authScreen");
  const authErr = el("authErr");
  const sidebar = el("sidebar");
  const expandBtn = el("expandBtn");
  const stream = el("stream");
  const streamInner = el("streamInner");
  const hero = el("hero");
  const promptInput = el("promptInput");
  const sendBtn = el("sendBtn");
  const statusChip = el("statusChip");
  const modelPopover = el("modelPopover");
  const popProviderSelect = el("popProviderSelect");
  const popModelInput = el("popModelInput");
  const confirmToggle = el("confirmToggle");
  const settingsModal = el("settingsModal");
  const modalBody = el("modalBody");
  const settingsStatus = el("settingsStatus");

  const esc = (s) => String(s || "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
  const renderMd = (t) => {
    let h = esc(t);
    h = h.replace(/```([\s\S]*?)```/g, (_, c) => `<pre><code>${c.trim()}</code></pre>`);
    h = h.replace(/`([^`\n]+)`/g, "<code>$1</code>");
    h = h.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    return h;
  };
  const scrollBottom = () => { stream.scrollTop = stream.scrollHeight; };

  function showToast(msg, ms = 4000) {
    const t = el("toast");
    el("toastText").textContent = msg;
    t.classList.add("show");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => t.classList.remove("show"), ms);
  }

  function showAuthError(msg) {
    authErr.textContent = msg;
    authErr.classList.toggle("show", Boolean(msg));
  }

  function setStatus(txt, dotMode = "") {
    statusChip.textContent = txt;
    el("activeDot").className = "dot " + (dotMode || (state.providers[state.config.provider]?.local ? "local" : "ready"));
  }

  function shortName(p) {
    if (!p || p === ".") return "workspace";
    const parts = p.replace(/\\/g, "/").split("/").filter(Boolean);
    return parts.length ? parts[parts.length - 1] : p;
  }

  function updateAuthUI() {
    if (state.account && state.account.email) {
      authScreen.classList.add("hidden");
      el("accountEmail").textContent = state.account.email;
      el("accountAvatar").textContent = state.account.email.charAt(0).toUpperCase();
    } else {
      authScreen.classList.remove("hidden");
      el("accountEmail").textContent = "Not signed in";
      el("accountAvatar").textContent = "U";
    }
  }

  const CHATS_KEY = "flame_saved_chats_v1";

  function loadChatsLocal() {
    try {
      const raw = localStorage.getItem(CHATS_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch { return []; }
  }

  function persistChats() {
    try { localStorage.setItem(CHATS_KEY, JSON.stringify(state.chats)); } catch {}
    if (state.connected && window.pywebview.api.save_chats) {
      window.pywebview.api.save_chats(state.chats);
    }
  }

  function getActiveChat(createIfMissing = false, titleHint = "") {
    let chat = state.chats.find((c) => c.id === state.activeChatId);
    if (!chat && createIfMissing) {
      const title = (titleHint || "New chat").trim().slice(0, 42);
      chat = { id: "chat_" + Date.now() + "_" + Math.random().toString(36).slice(2, 6), title, updatedAt: Date.now(), items: [] };
      state.chats.unshift(chat);
      state.activeChatId = chat.id;
      renderChatsList();
      persistChats();
    }
    return chat;
  }

  function recordChatItem(item, titleHint = "") {
    const chat = getActiveChat(true, titleHint);
    if (chat.items.length === 0 && titleHint) chat.title = titleHint.trim().slice(0, 42);
    chat.items.push(item);
    chat.updatedAt = Date.now();
    // Move active chat to top
    state.chats = [chat, ...state.chats.filter((c) => c.id !== chat.id)];
    renderChatsList();
    persistChats();
  }

  function renderChatsList() {
    const box = el("chatsList");
    if (!box) return;
    box.innerHTML = "";
    if (!state.chats.length) {
      box.innerHTML = `<div class="chats-empty">No saved chats yet</div>`;
      return;
    }
    state.chats.forEach((chat) => {
      const row = document.createElement("div");
      row.className = "chat-item" + (chat.id === state.activeChatId ? " active" : "");
      row.innerHTML = `<span class="chat-item-title">${esc(chat.title || "Untitled chat")}</span><button class="chat-del" title="Delete chat">×</button>`;
      row.querySelector(".chat-item-title").addEventListener("click", () => openChat(chat.id));
      row.querySelector(".chat-del").addEventListener("click", (e) => {
        e.stopPropagation();
        deleteChat(chat.id);
      });
      box.appendChild(row);
    });
  }

  async function openChat(chatId) {
    if (state.running) await forceStop();
    const chat = state.chats.find((c) => c.id === chatId);
    if (!chat) return;
    state.activeChatId = chat.id;
    streamInner.querySelectorAll(".msg-user, .msg-assistant, .msg-error, .tool-wrap, .img-gen-card").forEach((n) => n.remove());
    state.toolCards = {};
    if (!chat.items || !chat.items.length) {
      if (hero) hero.style.display = "flex";
    } else {
      hideHero();
      chat.items.forEach((it) => {
        if (it.type === "user") addUser(it.text, false);
        else if (it.type === "assistant") addAssistant(it.text, false);
        else if (it.type === "error") addError(it.text, false);
      });
    }
    if (state.connected) await window.pywebview.api.clear_chat();
    renderChatsList();
    setStatus("Ready");
  }

  function deleteChat(chatId) {
    state.chats = state.chats.filter((c) => c.id !== chatId);
    if (state.activeChatId === chatId) {
      state.activeChatId = null;
      streamInner.querySelectorAll(".msg-user, .msg-assistant, .msg-error, .tool-wrap, .img-gen-card").forEach((n) => n.remove());
      state.toolCards = {};
      if (hero) hero.style.display = "flex";
    }
    renderChatsList();
    persistChats();
  }

  async function forceStop() {
    setRunning(false);
    setStatus("Force stopped", "warn");
    if (state.connected) {
      await window.pywebview.api.stop_agent();
    }
    // Mark any in-flight tool cards as stopped immediately
    Object.values(state.toolCards).forEach((w) => {
      const b = w.querySelector('[data-role="badge"]');
      if (b && (b.textContent.includes("running") || b.textContent.includes("approval"))) {
        b.className = "tool-badge b-err";
        b.textContent = "force stopped";
      }
      const ap = w.querySelector('[data-role="approval"]');
      if (ap) ap.style.display = "none";
    });
  }

  function renderSidebarLists() {
    const localList = el("localList");
    const cloudList = el("cloudList");
    localList.innerHTML = "";
    cloudList.innerHTML = "";
    popProviderSelect.innerHTML = "";

    Object.entries(state.providers).forEach(([pid, meta]) => {
      const btn = document.createElement("button");
      btn.className = "side-item" + (state.config.provider === pid ? " active" : "");
      const readyLocal = Boolean(state.config.exe_paths?.[pid]);
      const hasKey = Boolean(state.config.api_keys?.[pid] || state.envKeys?.[pid]);
      const dotCls = meta.local ? (readyLocal ? "local" : "warn") : (hasKey ? "ready" : "");
      btn.innerHTML = `<span class="side-item-left"><span class="dot ${dotCls}"></span><span>${esc(meta.label || meta.name)}</span></span>`;
      btn.addEventListener("click", async () => {
        state.config.provider = pid;
        updateChrome();
        if (state.connected) await window.pywebview.api.save_settings({ provider: pid });
      });
      (meta.local ? localList : cloudList).appendChild(btn);

      const opt = document.createElement("option");
      opt.value = pid;
      opt.textContent = meta.label || meta.name;
      popProviderSelect.appendChild(opt);
    });
  }

  function updateExeBanner() {
    const pid = state.config.provider;
    const meta = state.providers[pid] || state.providers.openai;
    const banner = el("exeBanner");
    const txt = el("exeBannerText");
    const launchBtn = el("launchExeBannerBtn");
    const exe = state.config.exe_paths?.[pid] || "";

    if (!meta.local) {
      banner.classList.remove("show");
      return;
    }
    banner.classList.add("show");
    if (!exe) {
      txt.innerHTML = `Start <strong>${esc(meta.name)}</strong> in a terminal (auto-detected) or pick its <code>.exe</code> to launch it.`;
      launchBtn.style.display = "none";
    } else {
      txt.innerHTML = `Local executable: <code>${esc(shortName(exe))}</code>`;
      launchBtn.style.display = "inline-flex";
    }
  }

  function updateChrome() {
    const pid = state.config.provider;
    const meta = state.providers[pid] || state.providers.openai;
    const model = state.config.models[pid] || meta.default_model;
    el("activeModelLabel").textContent = `${meta.name} · ${model}`;
    el("activeDot").className = "dot " + (meta.local ? (state.config.exe_paths?.[pid] ? "local" : "warn") : "ready");
    el("workspaceLabel").textContent = shortName(state.config.workspace);
    el("workspaceLabel").parentElement.title = state.config.workspace || ".";
    el("getKeyTopBtn").style.display = meta.key_url ? "inline-flex" : "none";
    confirmToggle.checked = Boolean(state.config.confirm_commands);
    popProviderSelect.value = pid;
    popModelInput.value = model;
    el("popExeWrap").style.display = meta.local ? "block" : "none";
    el("popExeInput").value = state.config.exe_paths?.[pid] || "";
    updateExeBanner();
    renderSidebarLists();
  }

  function hideHero() { if (hero) hero.style.display = "none"; }
  function addUser(text, save = true) { hideHero(); const d = document.createElement("div"); d.className = "msg-user"; d.innerHTML = `<div class="bubble">${esc(text)}</div>`; streamInner.appendChild(d); scrollBottom(); if (save) recordChatItem({ type: "user", text }, text); }
  function addAssistant(text, save = true) { hideHero(); const d = document.createElement("div"); d.className = "msg-assistant"; d.innerHTML = `<div class="sparkle-avatar">${SPARKLE_SVG}</div><div class="content">${renderMd(text)}</div>`; streamInner.appendChild(d); scrollBottom(); if (save) recordChatItem({ type: "assistant", text }); }
  function addError(text, save = true) { hideHero(); const d = document.createElement("div"); d.className = "msg-error"; d.textContent = text; streamInner.appendChild(d); scrollBottom(); if (save) recordChatItem({ type: "error", text }); }

  function addToolCard(id, command, step) {
    hideHero();
    const wrap = document.createElement("div");
    wrap.className = "tool-wrap";
    wrap.innerHTML = `
      <div class="tool-top">
        <span class="tool-cmd-preview">$ ${esc(command)}</span>
        <span class="tool-badge b-run" data-role="badge">step ${step || 1} · running</span>
      </div>
      <div class="tool-approval" data-role="approval">
        <span>Run this command in your workspace?</span>
        <div style="display:flex; gap:6px;">
          <button class="pill-btn sm danger" data-act="deny">Deny</button>
          <button class="pill-btn sm ok" data-act="approve">Run</button>
        </div>
      </div>
      <div class="tool-body" data-role="body"></div>`;
    wrap.querySelector(".tool-top").addEventListener("click", () => {
      if (wrap.querySelector('[data-role="body"]').textContent.trim()) wrap.classList.toggle("open");
    });
    wrap.querySelector('[data-act="approve"]').addEventListener("click", () => {
      wrap.querySelector('[data-role="approval"]').style.display = "none";
      const b = wrap.querySelector('[data-role="badge"]');
      b.className = "tool-badge b-run"; b.textContent = "running";
      if (state.connected) window.pywebview.api.approve_command(true);
    });
    wrap.querySelector('[data-act="deny"]').addEventListener("click", () => {
      wrap.querySelector('[data-role="approval"]').style.display = "none";
      if (state.connected) window.pywebview.api.approve_command(false);
    });
    streamInner.appendChild(wrap);
    state.toolCards[id] = wrap;
    scrollBottom();
  }

  function setRunning(flag) {
    state.running = flag;
    sendBtn.innerHTML = flag ? STOP_SVG : SEND_SVG;
    sendBtn.className = "send-btn" + (flag ? " stop" : "");
  }

  const agentCursor = el("agentCursor");
  const agentCursorTag = el("agentCursorTag");
  const cmdMenu = el("cmdMenu");

  window.__cursorPos = { x: Math.round(window.innerWidth * 0.5), y: Math.round(window.innerHeight * 0.5) };

  window.__decodeScreen = () => {
    const items = [];
    const seen = new Set();
    const sel = "button, input, textarea, select, [role='button'], .chat-item, .tool-wrap, .starter-pill";
    document.querySelectorAll(sel).forEach((node) => {
      const r = node.getBoundingClientRect();
      if (r.width < 8 || r.height < 8) return;
      if (r.bottom < 0 || r.right < 0 || r.top > window.innerHeight || r.left > window.innerWidth) return;
      const style = window.getComputedStyle(node);
      if (style.display === "none" || style.visibility === "hidden" || parseFloat(style.opacity || "1") < 0.1) return;
      const cx = Math.round(r.left + r.width / 2);
      const cy = Math.round(r.top + r.height / 2);
      const tag = node.tagName.toLowerCase();
      const rawText = (node.innerText || node.getAttribute("aria-label") || node.getAttribute("title") || node.getAttribute("placeholder") || node.value || "").replace(/\s+/g, " ").trim().slice(0, 60);
      const key = `${tag}:${cx}:${cy}:${rawText}`;
      if (seen.has(key)) return;
      seen.add(key);
      items.push(`[${tag}] "${rawText || "(unlabeled)"}" @ (${cx}, ${cy})`);
    });
    const header = `Window: ${window.innerWidth}x${window.innerHeight} | Flame cursor @ (${window.__cursorPos.x}, ${window.__cursorPos.y}) | Active chat msgs: ${streamInner.children.length}`;
    return header + "\nVisible elements:\n" + items.slice(0, 45).join("\n");
  };

  window.__moveCursorToXY = (x, y, label = "Flame", doClick = false) => {
    if (!agentCursor) return false;
    const cx = Math.max(12, Math.min(window.innerWidth - 60, Math.round(Number(x) || 0)));
    const cy = Math.max(12, Math.min(window.innerHeight - 30, Math.round(Number(y) || 0)));
    window.__cursorPos = { x: cx, y: cy };
    agentCursorTag.textContent = label || "Flame";
    agentCursor.style.left = cx + "px";
    agentCursor.style.top = cy + "px";
    agentCursor.classList.add("active");
    if (doClick) {
      setTimeout(() => {
        agentCursor.classList.add("click");
        const target = document.elementFromPoint(cx, cy);
        if (target && !agentCursor.contains(target) && typeof target.click === "function") {
          target.click();
        }
        setTimeout(() => agentCursor.classList.remove("click"), 180);
      }, 460);
    }
    clearTimeout(moveAgentCursor._hideTimer);
    moveAgentCursor._hideTimer = setTimeout(() => {
      if (!state.running) agentCursor.classList.remove("active");
    }, 3500);
    return true;
  };

  const SLASH_COMMANDS = [
    { cmd: "/help", desc: "List commands" },
    { cmd: "/image", desc: "Animate image generation" },
    { cmd: "/status", desc: "Provider & exe status" },
    { cmd: "/models", desc: "Open model picker" },
    { cmd: "/exe", desc: "Auto-detect local .exe" },
    { cmd: "/workspace", desc: "Pick workspace folder" },
    { cmd: "/search", desc: "Search the web" },
    { cmd: "/see", desc: "Decode screen to text" },
    { cmd: "/cursor", desc: "Demo Flame cursor" },
    { cmd: "/clear", desc: "Start a new chat" },
  ];

  function moveAgentCursor(target, label = "Flame", doClick = false) {
    if (!agentCursor) return;
    let x = window.innerWidth * 0.5;
    let y = window.innerHeight * 0.5;
    if (target && target.getBoundingClientRect) {
      const r = target.getBoundingClientRect();
      x = Math.max(24, Math.min(window.innerWidth - 140, r.left + r.width * 0.35));
      y = Math.max(24, Math.min(window.innerHeight - 60, r.top + r.height * 0.45));
    }
    agentCursorTag.textContent = label;
    window.__cursorPos = { x: Math.round(x), y: Math.round(y) };
    agentCursor.style.left = x + "px";
    agentCursor.style.top = y + "px";
    agentCursor.classList.add("active");
    if (doClick) {
      setTimeout(() => {
        agentCursor.classList.add("click");
        setTimeout(() => agentCursor.classList.remove("click"), 180);
      }, 420);
    }
    clearTimeout(moveAgentCursor._hideTimer);
    moveAgentCursor._hideTimer = setTimeout(() => {
      if (!state.running) agentCursor.classList.remove("active");
    }, 2800);
  }

  function isImagePrompt(text) {
    const low = text.toLowerCase();
    return low.startsWith("/image") ||
      /\b(generate|create|draw|make|paint|render)\b.{0,22}\b(image|picture|photo|art|illustration|wallpaper|logo|icon)\b/.test(low);
  }

  function addImageGenCard(promptText) {
    hideHero();
    const cleanPrompt = promptText.replace(/^\/image\s*/i, "").trim() || "abstract warm flame artwork";
    const card = document.createElement("div");
    card.className = "img-gen-card";
    card.innerHTML = `
      <div class="img-gen-stage" data-role="stage">
        <div class="img-gen-orb">${SPARKLE_SVG}</div>
        <div class="img-gen-label" data-role="label">Generating image…</div>
        <div class="img-gen-bar"><span></span></div>
      </div>
      <div class="img-gen-meta">
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(cleanPrompt)}</span>
        <span class="tool-badge b-run" data-role="badge">rendering</span>
      </div>`;
    streamInner.appendChild(card);
    scrollBottom();
    moveAgentCursor(card, "Generating image", false);

    // Smooth visual status progression while rendering
    const lbl = card.querySelector('[data-role="label"]');
    const badge = card.querySelector('[data-role="badge"]');
    const stage = card.querySelector('[data-role="stage"]');
    const t1 = setTimeout(() => { if (lbl.isConnected && !stage.classList.contains("done")) lbl.textContent = "Shaping composition & lighting…"; }, 1200);
    const t2 = setTimeout(() => { if (lbl.isConnected && !stage.classList.contains("done")) lbl.textContent = "Refining fine details…"; }, 2500);
    return { card, stage, lbl, badge, timers: [t1, t2], prompt: cleanPrompt };
  }

  function finishImageGenCard(handle, dataUrl = "") {
    if (!handle || !handle.stage.isConnected) return;
    handle.timers.forEach(clearTimeout);
    handle.stage.classList.add("done");
    handle.badge.className = "tool-badge b-ok";
    handle.badge.textContent = dataUrl ? "done" : "ready";
    if (dataUrl) {
      handle.stage.innerHTML = `<img src="${dataUrl}" alt="${esc(handle.prompt)}" />`;
    } else {
      handle.stage.innerHTML = `<div style="position:relative;z-index:2;text-align:center;padding:18px;">
        <div style="margin-bottom:8px;">${SPARKLE_SVG}</div>
        <div style="font-size:13.5px;color:var(--text);font-weight:500;">Image preview animated</div>
        <div style="font-size:12px;color:var(--muted);margin-top:4px;">Connect an image-capable model or tool to render final pixels.</div>
      </div>`;
    }
    scrollBottom();
  }

  async function runSlashCommand(raw) {
    const [cmd, ...rest] = raw.trim().split(/\s+/);
    const arg = rest.join(" ").trim();
    const lc = cmd.toLowerCase();
    addUser(raw);
    moveAgentCursor(promptInput, `Running ${lc}`, true);

    if (lc === "/help") {
      addAssistant(
        "**Flame commands:**\n" +
        "`/help` — show this command list\n" +
        "`/image <prompt>` — start the image generation animation\n" +
        "`/status` — show active provider, model, and local executable\n" +
        "`/models` — open the quick model picker\n" +
        "`/exe` — auto-detect `llama.exe` / `llama-server.exe`\n" +
        "`/workspace` — choose your workspace folder\n" +
        "`/cursor` — preview Flame's cursor motion\n" +
        "`/clear` — start a new chat"
      );
      return true;
    }
    if (lc === "/clear") {
      el("newChatBtn").click();
      return true;
    }
    if (lc === "/status") {
      const pid = state.config.provider;
      const meta = state.providers[pid] || {};
      const model = state.config.models[pid] || meta.default_model || "";
      const exe = state.config.exe_paths?.[pid] || "none";
      addAssistant(`**Provider:** ${meta.label || pid}\n**Model:** \`${model}\`\n**Workspace:** \`${state.config.workspace || "."}\`\n**Local .exe:** \`${exe}\``);
      return true;
    }
    if (lc === "/models") {
      el("modelTrigger").click();
      moveAgentCursor(el("modelPopover"), "Picking model", true);
      return true;
    }
    if (lc === "/exe") {
      await runLlamaAutodetect(true);
      addAssistant("Checked common folders and `PATH` for `llama.exe` / `llama-server.exe`.");
      return true;
    }
    if (lc === "/workspace") {
      await pickFolder();
      return true;
    }
    if (lc === "/search") {
      if (!arg) { addAssistant("Usage: `/search <query>`"); return true; }
      if (state.connected && window.pywebview.api.web_search_direct) {
        const res = await window.pywebview.api.web_search_direct(arg);
        addAssistant(res || "No results.");
      } else {
        addAssistant("Run `python flame.py` to search the web.");
      }
      return true;
    }
    if (lc === "/see") {
      const snap = window.__decodeScreen();
      addAssistant("**Screen decoded to text:**\n```\n" + snap + "\n```");
      return true;
    }
    if (lc === "/cursor") {
      moveAgentCursor(el("modelTrigger"), "Model selector", true);
      setTimeout(() => moveAgentCursor(el("openSettingsBtn"), "Settings & keys", true), 800);
      setTimeout(() => moveAgentCursor(el("sendBtn"), "Ready to run", true), 1600);
      return true;
    }
    if (lc === "/image") {
      const h = addImageGenCard(raw);
      setTimeout(() => finishImageGenCard(h, ""), 3400);
      return true;
    }
    return false;
  }

  function updateCmdMenu() {
    const val = promptInput.value;
    if (!val.startsWith("/") || val.includes(" ")) {
      cmdMenu.classList.remove("open");
      return;
    }
    const q = val.toLowerCase();
    const matches = SLASH_COMMANDS.filter((c) => c.cmd.startsWith(q));
    if (!matches.length) {
      cmdMenu.classList.remove("open");
      return;
    }
    cmdMenu.innerHTML = "";
    matches.forEach((m) => {
      const b = document.createElement("button");
      b.className = "cmd-item";
      b.innerHTML = `<code>${m.cmd}</code><span>${m.desc}</span>`;
      b.addEventListener("click", () => {
        promptInput.value = m.cmd === "/image" ? "/image " : m.cmd;
        cmdMenu.classList.remove("open");
        promptInput.focus();
      });
      cmdMenu.appendChild(b);
    });
    const r = promptInput.getBoundingClientRect();
    cmdMenu.style.left = Math.max(12, r.left) + "px";
    cmdMenu.style.bottom = (window.innerHeight - r.top + 14) + "px";
    cmdMenu.classList.add("open");
  }

  window.__agentEvent = (evt) => {
    if (!evt || !evt.type) return;
    const d = evt.data || {};
    switch (evt.type) {
      case "key_captured":
        state.config.api_keys[d.provider] = d.masked || state.config.api_keys[d.provider];
        if (d.real_saved) showToast(`API key detected and saved for ${d.label || d.provider}.`);
        updateChrome();
        break;
      case "cursor_move":
        window.__moveCursorToXY(d.x, d.y, d.label || "Flame", Boolean(d.click)); break;
      case "status":
        setStatus(d.text || "Ready", "pulse"); break;
      case "loop_start":
        setRunning(true); setStatus("Running loop…", "pulse"); break;
      case "thinking":
        setStatus(`Thinking (step ${d.step}/${d.max_steps})`, "pulse");
        moveAgentCursor(el("sendBtn"), `Thinking · ${d.step}`, false); break;
      case "assistant_text":
        addAssistant(d.text);
        moveAgentCursor(streamInner.lastElementChild, "Replying", false); break;
      case "tool_call":
        addToolCard(d.id, d.command, d.step);
        moveAgentCursor(state.toolCards[d.id], "Running command", true); break;
      case "approval_needed": {
        const w = state.toolCards[d.id];
        if (w) {
          const b = w.querySelector('[data-role="badge"]');
          b.className = "tool-badge b-wait"; b.textContent = "approval needed";
          w.querySelector('[data-role="approval"]').style.display = "flex";
        }
        setStatus("Waiting for approval", "warn"); scrollBottom(); break;
      }
      case "tool_result": {
        const w = state.toolCards[d.id];
        if (w) {
          const ok = d.exit_code === 0;
          const b = w.querySelector('[data-role="badge"]');
          b.className = "tool-badge " + (ok ? "b-ok" : "b-err");
          b.textContent = d.denied ? "denied" : (ok ? `done${d.elapsed_ms ? ` · ${d.elapsed_ms}ms` : ""}` : `exit ${d.exit_code}`);
          const body = w.querySelector('[data-role="body"]');
          body.textContent = [d.stdout, d.stderr].filter(Boolean).join("\n").trim() || "(no output)";
          body.className = "tool-body" + (ok ? "" : " is-err");
          if (!ok) w.classList.add("open");
        }
        scrollBottom(); break;
      }
      case "error":
        addError(d.text || "Error"); break;
      case "loop_done":
        setRunning(false); setStatus(d.error ? "Error" : "Ready", d.error ? "warn" : ""); break;
    }
  };

  async function sendOrStop() {
    if (state.running) {
      await forceStop();
      return;
    }
    const text = promptInput.value.trim();
    if (!text) return;
    cmdMenu.classList.remove("open");
    if (text.startsWith("/")) {
      promptInput.value = "";
      promptInput.style.height = "auto";
      const handled = await runSlashCommand(text);
      if (handled) return;
    }
    if (isImagePrompt(text)) {
      promptInput.value = "";
      promptInput.style.height = "auto";
      addUser(text);
      const imgHandle = addImageGenCard(text);
      setTimeout(() => finishImageGenCard(imgHandle, ""), 3400);
      return;
    }
    const pid = state.config.provider;
    const meta = state.providers[pid];
    // Allow sending immediately if a local server is already running in a terminal
    promptInput.value = "";
    promptInput.style.height = "auto";
    addUser(text);

    if (!state.connected) {
      setRunning(true);
      setTimeout(() => {
        const simId = "sim_" + Date.now();
        addToolCard(simId, "ls -la", 1);
        setTimeout(() => {
          window.__agentEvent({ type: "tool_result", data: { id: simId, exit_code: 0, elapsed_ms: 8, stdout: "flame.py", stderr: "" } });
          addAssistant("Run `python flame.py` locally to execute real commands and connect your account or local `.exe`.");
          setRunning(false); setStatus("Ready");
        }, 400);
      }, 250);
      return;
    }

    const model = state.config.models[pid] || meta.default_model;
    const res = await window.pywebview.api.send_message(text, pid, model);
    if (!res || !res.ok) {
      addError((res && res.error) || "Could not start agent loop.");
      setStatus("Ready");
    }
  }

  // Auth actions
  document.querySelectorAll(".auth-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".auth-tab").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.authMode = btn.dataset.authmode;
      el("emailAuthBtn").textContent = state.authMode === "signup" ? "Create account with email" : "Sign in with email";
      showAuthError("");
    });
  });

  el("browserAuthBtn").addEventListener("click", async () => {
    const pid = el("authProviderSelect").value;
    showAuthError("");
    if (state.connected) {
      const res = await window.pywebview.api.sign_in_browser(pid);
      if (res?.ok) {
        state.account = res.account;
        state.config.provider = pid;
        updateAuthUI();
        updateChrome();
        if (state.providers[pid]?.key_url) {
          showToast("Browser opened — copy your API key and Flame will save it automatically.");
        } else {
          showToast("Signed in. Select your local .exe file to continue.");
        }
      } else {
        showAuthError(res?.error || "Could not open browser.");
      }
    } else {
      state.account = { email: "browser-user@local", method: "browser" };
      state.config.provider = pid;
      updateAuthUI();
      updateChrome();
      showToast("Preview sign-in complete.");
    }
  });

  el("emailAuthBtn").addEventListener("click", async () => {
    const email = el("authEmail").value.trim();
    const password = el("authPassword").value;
    const pid = el("authProviderSelect").value;
    if (!email || !email.includes("@")) { showAuthError("Enter a valid email address."); return; }
    if (!password || password.length < 6) { showAuthError("Password must be at least 6 characters."); return; }
    showAuthError("");
    if (state.connected) {
      const res = await window.pywebview.api.sign_in_email(email, password, state.authMode, pid);
      if (res?.ok) {
        state.account = res.account;
        state.config.provider = pid;
        updateAuthUI();
        updateChrome();
        if (state.providers[pid]?.key_url) {
          showToast("Opened your provider in the browser — copy the key to auto-save it.");
        }
      } else {
        showAuthError(res?.error || "Authentication failed.");
      }
    } else {
      state.account = { email, method: "email" };
      state.config.provider = pid;
      updateAuthUI();
      updateChrome();
    }
  });

  el("signOutBtn").addEventListener("click", async () => {
    if (state.connected) await window.pywebview.api.sign_out();
    state.account = null;
    updateAuthUI();
  });

  async function pickLocalExe(pid) {
    if (!state.connected) {
      showToast("Run python flame.py to browse for a local .exe.");
      return;
    }
    const res = await window.pywebview.api.pick_executable(pid);
    if (res?.ok) {
      state.config.exe_paths = state.config.exe_paths || {};
      state.config.exe_paths[pid] = res.path;
      updateChrome();
      if (settingsModal.classList.contains("open")) renderSettingsTab();
      showToast(`Selected ${shortName(res.path)}`);
    }
  }

  el("pickExeBannerBtn").addEventListener("click", () => pickLocalExe(state.config.provider));
  el("scanExeBannerBtn").addEventListener("click", async () => {
    const running = await checkRunningLlama(true);
    if (!running) await runLlamaAutodetect(true);
  });

  async function checkRunningLlama(showMissingToast = false) {
    if (!state.connected || !window.pywebview.api.detect_running_llama) return false;
    const res = await window.pywebview.api.detect_running_llama();
    if (res && res.running) {
      state.config.base_urls = state.config.base_urls || {};
      state.config.base_urls.llama_server = res.base_url;
      if (res.model) {
        state.config.models = state.config.models || {};
        state.config.models.llama_server = res.model;
      }
      if (res.models && res.models.length) populateDatalist(res.models);
      updateChrome();
      if (res.needs_key) {
        setStatus(`llama-server on :${res.port} needs API key`, "warn");
        showToast(`Found llama-server on port ${res.port}. Enter its --api-key in Settings.`);
      } else {
        setStatus(`Connected · :${res.port}`, "local");
        showToast(
          `Connected to running llama-server on port ${res.port}` +
          (res.api_key_detected ? " (API key auto-detected)" : "") +
          (res.model ? ` · ${res.model}` : "")
        );
      }
      return true;
    }
    if (showMissingToast) showToast("No running llama-server detected in terminal.");
    return false;
  }
  el("exeChooserBrowseBtn").addEventListener("click", () => {
    el("exeChooserModal").classList.remove("open");
    pickLocalExe("llama_server");
  });

  function showExeChooser(paths) {
    const list = el("exeChooserList");
    list.innerHTML = "";
    paths.forEach((p) => {
      const card = document.createElement("button");
      card.className = "prov-card";
      card.style.cssText = "text-align:left;cursor:pointer;width:100%;font-family:var(--mono);font-size:12.5px;color:var(--text);transition:border-color .15s,background .15s;";
      card.innerHTML = `<div style="font-weight:600;font-family:var(--font);font-size:13.5px;">${esc(shortName(p))}</div><div style="color:var(--muted);word-break:break-all;font-size:11.5px;">${esc(p)}</div>`;
      card.addEventListener("mouseenter", () => { card.style.borderColor = "var(--accent-solid)"; });
      card.addEventListener("mouseleave", () => { card.style.borderColor = "var(--border)"; });
      card.addEventListener("click", async () => {
        el("exeChooserModal").classList.remove("open");
        state.config.exe_paths = state.config.exe_paths || {};
        state.config.exe_paths.llama_server = p;
        state.config.llama_exe_locked = true;
        if (state.connected) {
          await window.pywebview.api.select_llama_executable(p);
        }
        updateChrome();
        showToast(`Saved ${shortName(p)} as your default.`);
      });
      list.appendChild(card);
    });
    el("exeChooserModal").classList.add("open");
  }

  async function runLlamaAutodetect(force = false) {
    if (!state.connected) return;
    const res = await window.pywebview.api.autodetect_llama(force);
    if (!res) return;
    if (res.status === "already_set" && res.path) {
      state.config.exe_paths = state.config.exe_paths || {};
      state.config.exe_paths.llama_server = res.path;
      updateChrome();
    } else if (res.status === "auto_selected" && res.path) {
      state.config.exe_paths = state.config.exe_paths || {};
      state.config.exe_paths.llama_server = res.path;
      state.config.llama_exe_locked = true;
      updateChrome();
      showToast(`Found and saved ${shortName(res.path)}.`);
    } else if (res.status === "multiple" && Array.isArray(res.paths) && res.paths.length > 1) {
      showExeChooser(res.paths);
    } else if (force) {
      showToast("No llama.exe or llama-server.exe found. Select it manually.");
    }
  }
  el("popPickExeBtn").addEventListener("click", () => pickLocalExe(popProviderSelect.value));
  el("launchExeBannerBtn").addEventListener("click", async () => {
    if (!state.connected) return;
    const res = await window.pywebview.api.launch_executable(state.config.provider);
    showToast(res?.ok ? "Launched local executable." : (res?.error || "Launch failed."));
  });

  el("getKeyTopBtn").addEventListener("click", async () => {
    const pid = state.config.provider;
    if (state.connected) {
      const res = await window.pywebview.api.open_key_portal(pid);
      showToast(res?.ok ? "Opened browser — copy your key to auto-save it." : (res?.error || "No key portal for this provider."));
    } else {
      showToast("Run python flame.py to open the browser and auto-capture keys.");
    }
  });

  function renderSettingsTab() {
    modalBody.innerHTML = "";
    if (state.activeTab === "loop") {
      modalBody.innerHTML = `
        <div class="prov-card">
          <div class="grid2">
            <div><label class="field-lbl">Max steps per task</label><input type="number" id="cfgMaxSteps" min="1" max="100" value="${state.config.max_steps || 15}" /></div>
            <div><label class="field-lbl">Command timeout (seconds)</label><input type="number" id="cfgTimeout" min="5" max="600" value="${state.config.timeout_sec || 60}" /></div>
          </div>
          <div><label class="field-lbl">System prompt</label><textarea id="cfgSysPrompt" rows="5" class="field-ta mono">${esc(state.config.system_prompt || "")}</textarea></div>
        </div>`;
      return;
    }
    const wantLocal = state.activeTab === "local";
    Object.entries(state.providers).filter(([, m]) => Boolean(m.local) === wantLocal).forEach(([pid, meta]) => {
      const card = document.createElement("div");
      card.className = "prov-card";
      const envSet = state.envKeys[pid];
      const exeVal = state.config.exe_paths?.[pid] || "";
      const argsVal = state.config.exe_args?.[pid] || "";
      card.innerHTML = `
        <div class="prov-head">
          <div class="prov-title">
            <span>${esc(meta.label || meta.name)}</span>
            ${envSet ? `<span class="tool-badge b-ok">ENV SET</span>` : ""}
          </div>
          <div style="display:flex; align-items:center; gap:8px;">
            <span class="status-txt" id="ts_${pid}"></span>
            ${meta.key_url ? `<button class="pill-btn sm" data-getkey="${pid}">Get key</button>` : ""}
            <button class="pill-btn sm" data-test="${pid}">Test</button>
          </div>
        </div>
        ${meta.local ? `
        <div>
          <label class="field-lbl">Local executable (.exe required)</label>
          <div class="exe-row">
            <input type="text" class="mono" data-exe="${pid}" value="${esc(exeVal)}" placeholder="Select .exe file…" readonly />
            <button class="pill-btn sm" data-pickexe="${pid}">Select .exe</button>
            ${pid === "llama_server" ? `<button class="pill-btn sm" data-rescan="${pid}">Auto-detect</button>` : ""}
            <button class="pill-btn sm ok" data-launchexe="${pid}">Launch</button>
          </div>
        </div>
        ${pid === "llama_server" ? `
        <div>
          <label class="field-lbl">Model file (.gguf — single model mode)</label>
          <div class="exe-row">
            <input type="text" class="mono" data-gguf="${pid}" value="${esc(state.config.gguf_paths?.[pid] || "")}" placeholder="Select .gguf model…" readonly />
            <button class="pill-btn sm" data-pickgguf="${pid}">Select .gguf</button>
          </div>
        </div>
        <div>
          <label class="field-lbl">Models directory (--models-dir — multi-model mode)</label>
          <div class="exe-row">
            <input type="text" class="mono" data-mdir="${pid}" value="${esc(state.config.models_dirs?.[pid] || "")}" placeholder="Optional folder of .gguf files…" readonly />
            <button class="pill-btn sm" data-pickmdir="${pid}">Select folder</button>
          </div>
        </div>` : ""}
        <div>
          <label class="field-lbl">Launch arguments (optional)</label>
          <input type="text" class="mono" data-exeargs="${pid}" value="${esc(argsVal)}" placeholder="e.g. -m model.gguf --port 8080 --jinja" />
        </div>` : ""}
        <div class="grid2">
          <div><label class="field-lbl">Endpoint URL</label><input type="text" class="mono" data-url="${pid}" value="${esc(state.config.base_urls[pid] || meta.base_url)}" /></div>
          <div><label class="field-lbl">Default model</label><input type="text" class="mono" data-model="${pid}" value="${esc(state.config.models[pid] || meta.default_model)}" /></div>
        </div>
        <div>
          <label class="field-lbl">API key (${esc(meta.env_key)}${meta.local ? " · optional" : ""})</label>
          <input type="password" class="mono" data-key="${pid}" value="${esc(state.config.api_keys[pid] || "")}" placeholder="${envSet ? "Using environment variable" : (meta.local ? "Optional" : "Auto-captured when copied from browser")}" />
        </div>`;

      card.querySelector(`[data-test="${pid}"]`).addEventListener("click", async () => {
        const st = el(`ts_${pid}`);
        if (!state.connected) { st.className = "status-txt err"; st.textContent = "Run flame.py"; return; }
        st.className = "status-txt"; st.textContent = "Checking…";
        const u = card.querySelector(`[data-url="${pid}"]`).value.trim();
        const k = card.querySelector(`[data-key="${pid}"]`).value.trim();
        const res = await window.pywebview.api.test_connection(pid, u, k);
        st.className = "status-txt " + (res?.ok ? "ok" : "err");
        st.textContent = res?.ok ? res.message : (res?.error || "Failed").slice(0, 48);
        if (res?.ok && res.models?.length) populateDatalist(res.models);
      });
      const gk = card.querySelector(`[data-getkey="${pid}"]`);
      if (gk) gk.addEventListener("click", async () => {
        if (!state.connected) return;
        await window.pywebview.api.open_key_portal(pid);
        showToast("Browser opened — copy your key to auto-save it.");
      });
      const pe = card.querySelector(`[data-pickexe="${pid}"]`);
      if (pe) pe.addEventListener("click", () => pickLocalExe(pid));
      const rs = card.querySelector(`[data-rescan="${pid}"]`);
      if (rs) rs.addEventListener("click", () => { settingsModal.classList.remove("open"); runLlamaAutodetect(true); });
      const pg = card.querySelector(`[data-pickgguf="${pid}"]`);
      if (pg) pg.addEventListener("click", async () => {
        if (!state.connected) return;
        const res = await window.pywebview.api.pick_gguf(pid);
        if (res?.ok) {
          state.config.gguf_paths = state.config.gguf_paths || {};
          state.config.gguf_paths[pid] = res.path;
          renderSettingsTab();
          showToast(`Selected ${shortName(res.path)}`);
        }
      });
      const pm = card.querySelector(`[data-pickmdir="${pid}"]`);
      if (pm) pm.addEventListener("click", async () => {
        if (!state.connected) return;
        const res = await window.pywebview.api.pick_models_dir(pid);
        if (res?.ok) {
          state.config.models_dirs = state.config.models_dirs || {};
          state.config.models_dirs[pid] = res.path;
          renderSettingsTab();
          showToast(`Models dir set to ${shortName(res.path)}`);
        }
      });
      const le = card.querySelector(`[data-launchexe="${pid}"]`);
      if (le) le.addEventListener("click", async () => {
        collectModal();
        if (!state.connected) return;
        await window.pywebview.api.save_settings({ exe_args: state.config.exe_args });
        const res = await window.pywebview.api.launch_executable(pid);
        showToast(res?.ok ? "Launched local executable." : (res?.error || "Launch failed."));
      });
      modalBody.appendChild(card);
    });
  }

  function collectModal() {
    modalBody.querySelectorAll("[data-url]").forEach((i) => state.config.base_urls[i.dataset.url] = i.value.trim());
    modalBody.querySelectorAll("[data-model]").forEach((i) => state.config.models[i.dataset.model] = i.value.trim());
    modalBody.querySelectorAll("[data-key]").forEach((i) => state.config.api_keys[i.dataset.key] = i.value.trim());
    modalBody.querySelectorAll("[data-exeargs]").forEach((i) => {
      state.config.exe_args = state.config.exe_args || {};
      state.config.exe_args[i.dataset.exeargs] = i.value.trim();
    });
    if (el("cfgMaxSteps")) state.config.max_steps = Math.max(1, parseInt(el("cfgMaxSteps").value, 10) || 15);
    if (el("cfgTimeout")) state.config.timeout_sec = Math.max(5, parseInt(el("cfgTimeout").value, 10) || 60);
    if (el("cfgSysPrompt")) state.config.system_prompt = el("cfgSysPrompt").value;
  }

  function populateDatalist(models) {
    const dl = el("modelDatalist");
    dl.innerHTML = "";
    models.forEach((m) => { const o = document.createElement("option"); o.value = m; dl.appendChild(o); });
  }

  // Controls
  const toggleSidebar = (collapse) => {
    sidebar.classList.toggle("collapsed", collapse);
    expandBtn.style.display = collapse ? "inline-flex" : "none";
  };
  el("collapseBtn").addEventListener("click", () => toggleSidebar(true));
  expandBtn.addEventListener("click", () => toggleSidebar(false));
  el("themeBtn").addEventListener("click", () => {
    document.documentElement.dataset.theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  });
  el("newChatBtn").addEventListener("click", async () => {
    if (state.running) await forceStop();
    state.activeChatId = null;
    streamInner.querySelectorAll(".msg-user, .msg-assistant, .msg-error, .tool-wrap, .img-gen-card").forEach((n) => n.remove());
    state.toolCards = {};
    if (hero) hero.style.display = "flex";
    if (state.connected) await window.pywebview.api.clear_chat();
    renderChatsList();
    setStatus("Ready");
  });

  const pickFolder = async () => {
    if (!state.connected) return;
    const res = await window.pywebview.api.pick_workspace();
    if (res?.ok) { state.config.workspace = res.workspace; updateChrome(); }
  };
  el("pickFolderBtn").addEventListener("click", pickFolder);
  el("pickFolderTopBtn").addEventListener("click", pickFolder);
  confirmToggle.addEventListener("change", async () => {
    state.config.confirm_commands = confirmToggle.checked;
    if (state.connected) await window.pywebview.api.save_settings({ confirm_commands: state.config.confirm_commands });
  });

  el("modelTrigger").addEventListener("click", (e) => {
    e.stopPropagation();
    const r = e.currentTarget.getBoundingClientRect();
    modelPopover.style.left = Math.min(r.left, window.innerWidth - 324) + "px";
    modelPopover.style.top = (r.bottom + 8) + "px";
    modelPopover.classList.toggle("open");
  });
  document.addEventListener("click", (e) => {
    if (!modelPopover.contains(e.target) && !el("modelTrigger").contains(e.target)) modelPopover.classList.remove("open");
  });
  popProviderSelect.addEventListener("change", () => {
    const pid = popProviderSelect.value;
    popModelInput.value = state.config.models[pid] || state.providers[pid].default_model;
    el("popExeWrap").style.display = state.providers[pid].local ? "block" : "none";
    el("popExeInput").value = state.config.exe_paths?.[pid] || "";
  });
  el("popDetectBtn").addEventListener("click", async () => {
    if (!state.connected) return;
    const pid = popProviderSelect.value;
    setStatus("Detecting models…", "pulse");
    const res = await window.pywebview.api.test_connection(pid, state.config.base_urls[pid] || "", "");
    if (res?.ok) {
      populateDatalist(res.models || []);
      if (res.models?.length) popModelInput.value = res.models[0];
      setStatus(res.message || "Connected");
    } else {
      setStatus("Could not reach endpoint", "warn");
    }
  });
  el("popApplyBtn").addEventListener("click", async () => {
    const pid = popProviderSelect.value;
    state.config.provider = pid;
    state.config.models[pid] = popModelInput.value.trim() || state.providers[pid].default_model;
    updateChrome();
    modelPopover.classList.remove("open");
    if (state.connected) await window.pywebview.api.save_settings({ provider: pid, models: state.config.models });
  });

  el("openSettingsBtn").addEventListener("click", () => { settingsModal.classList.add("open"); renderSettingsTab(); });
  ["closeSettingsBtn", "cancelSettingsBtn"].forEach((id) => el(id).addEventListener("click", () => settingsModal.classList.remove("open")));
  settingsModal.querySelectorAll(".seg-tab").forEach((b) => {
    b.addEventListener("click", () => {
      collectModal();
      settingsModal.querySelectorAll(".seg-tab").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      state.activeTab = b.dataset.tab;
      renderSettingsTab();
    });
  });
  el("saveSettingsBtn").addEventListener("click", async () => {
    collectModal();
    updateChrome();
    if (state.connected) {
      const res = await window.pywebview.api.save_settings(state.config);
      settingsStatus.className = "status-txt " + (res?.ok ? "ok" : "err");
      settingsStatus.textContent = res?.ok ? "Saved." : "Failed to save.";
    }
    setTimeout(() => settingsModal.classList.remove("open"), 220);
  });

  sendBtn.addEventListener("click", sendOrStop);
  promptInput.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendOrStop(); } });
  promptInput.addEventListener("input", () => { promptInput.style.height = "auto"; promptInput.style.height = Math.min(promptInput.scrollHeight, 180) + "px"; updateCmdMenu(); });
  document.querySelectorAll(".starter-pill").forEach((p) => { p.addEventListener("click", () => { promptInput.value = p.dataset.prompt; promptInput.focus(); }); });

  async function init() {
    if (window.pywebview && window.pywebview.api) {
      state.connected = true;
      const res = await window.pywebview.api.get_state();
      if (res) {
        state.providers = res.providers || DEFAULT_PROVIDERS;
        if (Array.isArray(res.chats)) state.chats = res.chats;
        state.config = res.config || state.config;
        state.envKeys = res.env_keys_present || {};
        state.account = res.account || null;
      }
      setStatus("Ready");
    } else {
      state.chats = loadChatsLocal();
      setStatus("Ready");
    }
    updateAuthUI();
    updateChrome();
    renderChatsList();
    if (state.connected) {
      checkRunningLlama(false);
      runLlamaAutodetect(false);
    }
  }
  window.addEventListener("pywebviewready", init);
  setTimeout(() => { if (!state.connected) init(); }, 200);
})();
</script>
</body>
</html>
"""


def _hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()


def load_config() -> Dict[str, Any]:
    cfg: Dict[str, Any] = {
        "provider": "openai",
        "workspace": str(Path.cwd()),
        "confirm_commands": True,
        "max_steps": 15,
        "timeout_sec": 60,
        "system_prompt": DEFAULT_SYSTEM_PROMPT,
        "api_keys": {},
        "exe_paths": {},
        "exe_args": {},
        "gguf_paths": {},
        "models_dirs": {},
        "llama_exe_locked": False,
        "base_urls": {pid: meta["base_url"] for pid, meta in PROVIDERS.items()},
        "models": {pid: meta["default_model"] for pid, meta in PROVIDERS.items()},
        "users": {},
        "session": None,
        "chats": [],
    }
    if CONFIG_PATH.exists():
        try:
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                for k in ("provider", "workspace", "confirm_commands", "max_steps", "timeout_sec", "system_prompt", "session", "llama_exe_locked", "chats"):
                    if k in saved:
                        cfg[k] = saved[k]
                for dkey in ("api_keys", "exe_paths", "exe_args", "gguf_paths", "models_dirs", "base_urls", "models", "users"):
                    if isinstance(saved.get(dkey), dict):
                        cfg[dkey].update(saved[dkey])
        except Exception:
            pass
    return cfg


def save_config(cfg: Dict[str, Any]) -> None:
    try:
        CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        try:
            os.chmod(CONFIG_PATH, 0o600)
        except Exception:
            pass
    except Exception:
        pass


def get_effective_key(cfg: Dict[str, Any], provider_id: str) -> str:
    saved_key = (cfg.get("api_keys", {}).get(provider_id) or "").strip()
    if saved_key:
        return saved_key
    env_name = PROVIDERS.get(provider_id, {}).get("env_key", "")
    return (os.environ.get(env_name) or "").strip()


def read_clipboard_text() -> str:
    """Best-effort cross-platform clipboard read (stdlib only)."""
    try:
        if sys.platform == "darwin":
            return subprocess.check_output(["pbpaste"], text=True, timeout=2).strip()
        if sys.platform.startswith("win"):
            return subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
                text=True,
                timeout=2,
            ).strip()
        for cmd in (["xclip", "-o", "-selection", "clipboard"], ["xsel", "-ob"], ["wl-paste"]):
            try:
                return subprocess.check_output(cmd, text=True, timeout=2, stderr=subprocess.DEVNULL).strip()
            except Exception:
                continue
    except Exception:
        pass
    return ""


def call_json(
    url: str,
    method: str = "GET",
    headers: Optional[Dict[str, str]] = None,
    payload: Optional[Dict[str, Any]] = None,
    timeout: int = 120,
) -> Dict[str, Any]:
    data = None
    req_headers = {"Accept": "application/json", "User-Agent": "Flame/3.0"}
    if headers:
        req_headers.update(headers)
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        if exc.code == 401:
            raise RuntimeError(
                "401 Unauthorized — your llama-server/provider rejected the API key. "
                "Enter the exact --api-key value in Settings → Local (or check your cloud key)."
            ) from exc
        if exc.code == 404:
            raise RuntimeError(
                f"404 Not Found at {url} — check your endpoint URL (should end in /v1) "
                f"and verify the model name matches /v1/models. Details: {body[:400]}"
            ) from exc
        raise RuntimeError(f"Error {exc.code} from {url}: {body[:1000]}") from exc
    except urllib.error.URLError as exc:
        reason = str(exc.reason)
        if "10061" in reason or "refused" in reason.lower():
            raise RuntimeError(
                f"Nothing is listening at {url}. Start llama-server first "
                "(or select your .exe and .gguf model in Settings → Local and click Launch)."
            ) from exc
        raise RuntimeError(f"Connection failed: {reason}") from exc


def do_web_search(query: str, max_results: int = 6) -> str:
    q = (query or "").strip()
    if not q:
        return "ERROR: Empty search query."
    url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote_plus(q)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            page = resp.read().decode("utf-8", errors="replace")
    except Exception as exc:
        return f"ERROR: Web search failed: {exc}"

    results = []
    blocks = re.findall(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', page, flags=re.S)
    snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>|class="result__snippet"[^>]*>(.*?)</div>', page, flags=re.S)
    for i, (href, raw_title) in enumerate(blocks[:max_results]):
        title = html_lib.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
        if "uddg=" in href:
            m = re.search(r"uddg=([^&]+)", href)
            if m:
                href = urllib.parse.unquote(m.group(1))
        snip = ""
        if i < len(snippets):
            raw_snip = snippets[i][0] or snippets[i][1] or ""
            snip = html_lib.unescape(re.sub(r"<[^>]+>", "", raw_snip)).strip()
        results.append(f"{i+1}. {title}\n   URL: {href}\n   {snip}".strip())

    return "\n\n".join(results) if results else f"No results found for: {q}"


def do_fetch_webpage(url: str, max_chars: int = 8000) -> str:
    u = (url or "").strip()
    if not u.startswith(("http://", "https://")):
        return "ERROR: URL must start with http:// or https://"
    req = urllib.request.Request(
        u,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            page = resp.read().decode("utf-8", errors="replace")
    except Exception as exc:
        return f"ERROR: Could not fetch {u}: {exc}"
    page = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", page, flags=re.S | re.I)
    page = re.sub(r"<[^>]+>", " ", page)
    page = html_lib.unescape(page)
    page = re.sub(r"\s+", " ", page).strip()
    return page[:max_chars] if page else "(empty page)"


def normalize_shell_cmd(cmd: str) -> str:
    """Translate common Unix commands & python3 so commands don't fail on Windows cmd.exe."""
    c = (cmd or "").strip()
    if not sys.platform.startswith("win"):
        return c

    # python3 -> exact running Python executable
    if re.match(r"^python3(\s|$)", c):
        c = f'"{sys.executable}"' + c[7:]

    parts = c.split()
    if not parts:
        return c
    head = parts[0].lower()
    rest = parts[1:]

    if head == "ls":
        target = [a for a in rest if not a.startswith("-")]
        return "dir " + " ".join(target) if target else "dir"
    if head == "pwd":
        return "cd"
    if head == "clear":
        return "cls"
    if head == "cat" and rest:
        return "type " + " ".join(rest)
    if head == "which" and rest:
        return "where " + " ".join(rest)
    if head == "touch" and rest:
        return "type nul >> " + rest[0]
    if head == "mkdir":
        args = [a for a in rest if a != "-p"]
        return "mkdir " + " ".join(args) if args else c
    if head == "rm":
        flags = [a for a in rest if a.startswith("-")]
        targets = [a for a in rest if not a.startswith("-")]
        if not targets:
            return c
        if any("r" in f for f in flags):
            return "rmdir /s /q " + " ".join(targets)
        return "del /f /q " + " ".join(targets)
    if head == "cp":
        targets = [a for a in rest if not a.startswith("-")]
        if len(targets) >= 2:
            return f"copy /y {targets[0]} {targets[1]}"
    if head == "mv":
        targets = [a for a in rest if not a.startswith("-")]
        if len(targets) >= 2:
            return f"move /y {targets[0]} {targets[1]}"
    return c


def extract_fallback_tool_call(text: str) -> List[Tuple[str, str]]:
    calls: List[Tuple[str, str]] = []
    for match in re.finditer(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", text, flags=re.S):
        try:
            obj = json.loads(match.group(1))
            if obj.get("name") == "bash":
                args = obj.get("arguments") or {}
                if isinstance(args, str):
                    args = json.loads(args)
                cmd = args.get("command")
                if isinstance(cmd, str) and cmd.strip():
                    calls.append((f"call_{uuid.uuid4().hex[:8]}", cmd))
        except Exception:
            continue
    return calls


class AgentBridge:
    def __init__(self) -> None:
        self._window: Optional[Any] = None
        self.config: Dict[str, Any] = load_config()
        self._lock = threading.Lock()
        self._running = False
        self._cancel_event = threading.Event()
        self._pending_approval: Optional[threading.Event] = None
        self._approval_result = False
        self._history: List[Dict[str, Any]] = []
        self._watch_stop = threading.Event()
        self._local_procs: Dict[str, subprocess.Popen] = {}
        self._active_proc: Optional[subprocess.Popen] = None
        self._run_id: int = 0

    def attach_window(self, window: Any) -> None:
        self._window = window

    def _emit(self, event_type: str, data: Dict[str, Any]) -> None:
        if not self._window:
            return
        payload = json.dumps({"type": event_type, "data": data})
        try:
            self._window.evaluate_js(f"window.__agentEvent && window.__agentEvent({payload});")
        except Exception:
            pass

    def get_state(self) -> Dict[str, Any]:
        return {
            "providers": PROVIDERS,
            "config": {k: v for k, v in self.config.items() if k != "users"},
            "account": self.config.get("session"),
            "chats": self.config.get("chats", []),
            "env_keys_present": {
                pid: bool((os.environ.get(meta["env_key"]) or "").strip())
                for pid, meta in PROVIDERS.items()
            },
            "running": self._running,
        }

    # --- Auth & automatic browser key portal ---
    def sign_in_browser(self, provider_id: str) -> Dict[str, Any]:
        if provider_id not in PROVIDERS:
            provider_id = "openai"
        account = {"email": f"{PROVIDERS[provider_id]['name'].lower()}@account", "method": "browser"}
        self.config["session"] = account
        self.config["provider"] = provider_id
        save_config(self.config)
        self.open_key_portal(provider_id)
        return {"ok": True, "account": account}

    def sign_in_email(self, email: str, password: str, mode: str, provider_id: str) -> Dict[str, Any]:
        email = (email or "").strip().lower()
        if not email or "@" not in email:
            return {"ok": False, "error": "Enter a valid email address."}
        if not password or len(password) < 6:
            return {"ok": False, "error": "Password must be at least 6 characters."}

        users = self.config.setdefault("users", {})
        if mode == "signup":
            if email in users:
                return {"ok": False, "error": "An account with this email already exists. Switch to Sign in."}
            salt = secrets.token_hex(16)
            users[email] = {"salt": salt, "hash": _hash_password(password, salt)}
        else:
            record = users.get(email)
            if not record:
                return {"ok": False, "error": "No account found for this email. Switch to Sign up."}
            expected = _hash_password(password, record["salt"])
            if not hmac.compare_digest(expected, record["hash"]):
                return {"ok": False, "error": "Incorrect password."}

        account = {"email": email, "method": "email"}
        self.config["session"] = account
        if provider_id in PROVIDERS:
            self.config["provider"] = provider_id
        save_config(self.config)
        self.open_key_portal(provider_id)
        return {"ok": True, "account": account}

    def sign_out(self) -> Dict[str, Any]:
        self._watch_stop.set()
        self.config["session"] = None
        save_config(self.config)
        return {"ok": True}

    def open_key_portal(self, provider_id: str) -> Dict[str, Any]:
        meta = PROVIDERS.get(provider_id)
        if not meta or not meta.get("key_url"):
            return {"ok": False, "error": "No web key page for this local provider."}
        try:
            webbrowser.open(meta["key_url"])
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        self._start_clipboard_watch(provider_id)
        return {"ok": True}

    def _start_clipboard_watch(self, provider_id: str) -> None:
        self._watch_stop.set()
        self._watch_stop = threading.Event()
        stop_ev = self._watch_stop
        meta = PROVIDERS[provider_id]
        prefixes = meta.get("key_prefixes") or []
        initial = read_clipboard_text()

        def worker() -> None:
            deadline = time.time() + 180
            while not stop_ev.is_set() and time.time() < deadline:
                time.sleep(1.2)
                clip = read_clipboard_text()
                if not clip or clip == initial or " " in clip or "\n" in clip:
                    continue
                if len(clip) < 20 or len(clip) > 200:
                    continue
                if prefixes and not any(clip.startswith(p) for p in prefixes):
                    continue
                self.config.setdefault("api_keys", {})[provider_id] = clip
                save_config(self.config)
                self._emit("key_captured", {
                    "provider": provider_id,
                    "label": meta["label"],
                    "real_saved": True,
                })
                break

        threading.Thread(target=worker, daemon=True).start()

    # --- Settings & Local Executable ---
    def save_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(updates, dict):
            return {"ok": False, "error": "Invalid settings"}
        for k in ("provider", "workspace", "confirm_commands", "max_steps", "timeout_sec", "system_prompt"):
            if k in updates:
                self.config[k] = updates[k]
        for dkey in ("api_keys", "exe_paths", "exe_args", "gguf_paths", "models_dirs", "base_urls", "models"):
            if isinstance(updates.get(dkey), dict):
                self.config.setdefault(dkey, {}).update(
                    {k: str(v).strip().rstrip("/") if dkey == "base_urls" else str(v).strip() for k, v in updates[dkey].items()}
                )
        save_config(self.config)
        return {"ok": True, "config": {k: v for k, v in self.config.items() if k != "users"}}

    def _find_llama_executables(self) -> List[str]:
        targets = {"llama.exe", "llama-server.exe", "llama-cli.exe", "llama-server", "llama-cli", "llama.cpp.exe"}
        found: List[str] = []
        seen = set()

        def add_if_match(path_obj: Path) -> None:
            try:
                rp = str(path_obj.resolve())
            except Exception:
                rp = str(path_obj)
            key = rp.lower()
            if key not in seen and path_obj.is_file():
                seen.add(key)
                found.append(rp)

        # 1. PATH lookup
        for folder in os.environ.get("PATH", "").split(os.pathsep):
            if not folder:
                continue
            d = Path(folder)
            if not d.is_dir():
                continue
            for name in targets:
                cand = d / name
                if cand.is_file():
                    add_if_match(cand)

        # 2. Bounded scan of common folders (depth <= 4 for speed)
        roots: List[Path] = [Path.cwd(), Path.home()]
        for sub in ("Downloads", "Desktop", "Documents", "llama.cpp", "llama", "AI", "Models"):
            p = Path.home() / sub
            if p.is_dir():
                roots.append(p)
        if sys.platform.startswith("win"):
            for env_var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
                val = os.environ.get(env_var)
                if val and Path(val).is_dir():
                    roots.append(Path(val))

        visited_dirs = set()
        skip_names = {"node_modules", ".git", "Windows", "System32", "__pycache__", ".venv", "venv"}
        for root in roots:
            try:
                base_depth = len(root.parts)
                for dirpath, dirnames, filenames in os.walk(root):
                    dp = Path(dirpath)
                    if str(dp).lower() in visited_dirs:
                        dirnames[:] = []
                        continue
                    visited_dirs.add(str(dp).lower())
                    dirnames[:] = [d for d in dirnames if d not in skip_names and not d.startswith(".")]
                    if len(dp.parts) - base_depth >= 4:
                        dirnames[:] = []
                    for fn in filenames:
                        low = fn.lower()
                        if low in targets or (low.startswith("llama") and low.endswith(".exe")):
                            add_if_match(dp / fn)
                    if len(found) >= 15:
                        return found
            except Exception:
                continue
        return found

    def autodetect_llama(self, force: bool = False) -> Dict[str, Any]:
        saved_path = (self.config.get("exe_paths", {}).get("llama_server") or "").strip()
        locked = bool(self.config.get("llama_exe_locked"))
        if not force and locked and saved_path and os.path.isfile(saved_path):
            return {"status": "already_set", "path": saved_path}

        matches = self._find_llama_executables()
        if not matches:
            return {"status": "not_found", "paths": []}
        if len(matches) == 1:
            self.config.setdefault("exe_paths", {})["llama_server"] = matches[0]
            self.config["llama_exe_locked"] = True
            save_config(self.config)
            return {"status": "auto_selected", "path": matches[0]}
        return {"status": "multiple", "paths": matches}

    def select_llama_executable(self, path: str) -> Dict[str, Any]:
        chosen = (path or "").strip()
        if not chosen or not os.path.isfile(chosen):
            return {"ok": False, "error": "Selected file does not exist."}
        self.config.setdefault("exe_paths", {})["llama_server"] = chosen
        self.config["llama_exe_locked"] = True
        save_config(self.config)
        return {"ok": True, "path": chosen}

    def pick_executable(self, provider_id: str) -> Dict[str, Any]:
        if not self._window:
            return {"ok": False, "error": "Window not ready"}
        try:
            dialog_type = getattr(webview, "FileDialog", None)
            mode = dialog_type.OPEN if dialog_type else webview.OPEN_DIALOG
            file_types = ("Executable (*.exe)", "All files (*.*)") if sys.platform.startswith("win") else ("All files (*.*)",)
            result = self._window.create_file_dialog(mode, file_types=file_types)
            if result and len(result) > 0:
                chosen = str(result[0])
                self.config.setdefault("exe_paths", {})[provider_id] = chosen
                if provider_id == "llama_server":
                    self.config["llama_exe_locked"] = True
                save_config(self.config)
                return {"ok": True, "path": chosen}
            return {"ok": False, "cancelled": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _scan_llama_process_cmdlines(self) -> List[str]:
        lines: List[str] = []
        try:
            if sys.platform.startswith("win"):
                out = subprocess.check_output(
                    [
                        "powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'llama*' } | Select-Object -ExpandProperty CommandLine"
                    ],
                    text=True, timeout=4, stderr=subprocess.DEVNULL
                )
                lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
            else:
                out = subprocess.check_output(["ps", "-eo", "args"], text=True, timeout=3, stderr=subprocess.DEVNULL)
                lines = [ln.strip() for ln in out.splitlines() if "llama-server" in ln.lower() or "llama-cli" in ln.lower()]
        except Exception:
            pass
        return lines

    def detect_running_llama(self) -> Dict[str, Any]:
        """Auto-detect a llama-server already running in another terminal (port, host, --api-key, model ID)."""
        candidate_ports = [8080, 8081, 8000, 8088, 11434, 1234, 5000, 5001, 3000]
        found_key = ""
        found_host = "127.0.0.1"

        # First inspect running process command lines for exact --port, --host, and --api-key
        for cmdline in self._scan_llama_process_cmdlines():
            if "llama-server" not in cmdline.lower() and "--port" not in cmdline.lower():
                continue
            m_port = re.search(r"--port[=\s]+(\d+)", cmdline)
            if m_port:
                p = int(m_port.group(1))
                if p not in candidate_ports:
                    candidate_ports.insert(0, p)
                else:
                    candidate_ports.remove(p)
                    candidate_ports.insert(0, p)
            m_host = re.search(r"""--host[=\s]+([^\s"']+)""", cmdline)
            if m_host:
                h = m_host.group(1).strip()
                if h in ("0.0.0.0", "::", ""):
                    h = "127.0.0.1"
                found_host = h
            m_key = re.search(r"""--api-key[=\s]+("[^"]+"|'[^']+'|[^\s]+)""", cmdline)
            if m_key:
                found_key = m_key.group(1).strip().strip('"').strip("'")

        # Check saved port first
        saved_url = (self.config.get("base_urls", {}).get("llama_server") or "").strip()
        if saved_url:
            try:
                sp = urllib.parse.urlparse(saved_url).port
                if sp and sp not in candidate_ports:
                    candidate_ports.insert(0, sp)
            except Exception:
                pass

        for port in candidate_ports:
            url_base = f"http://{found_host}:{port}/v1"
            if not self._is_endpoint_open(url_base):
                continue
            key_to_try = found_key or get_effective_key(self.config, "llama_server")
            headers = {"Authorization": f"Bearer {key_to_try}"} if key_to_try else {}
            try:
                res = call_json(f"{url_base}/models", headers=headers, timeout=3)
                models = [m.get("id") for m in res.get("data", []) if isinstance(m, dict) and m.get("id")]
                self.config.setdefault("base_urls", {})["llama_server"] = url_base
                if key_to_try:
                    self.config.setdefault("api_keys", {})["llama_server"] = key_to_try
                if models:
                    self.config.setdefault("models", {})["llama_server"] = models[0]
                save_config(self.config)
                return {
                    "running": True,
                    "base_url": url_base,
                    "port": port,
                    "api_key_detected": bool(found_key),
                    "models": models,
                    "model": models[0] if models else "",
                }
            except RuntimeError as exc:
                if "401" in str(exc):
                    self.config.setdefault("base_urls", {})["llama_server"] = url_base
                    save_config(self.config)
                    return {
                        "running": True,
                        "needs_key": True,
                        "base_url": url_base,
                        "port": port,
                        "message": f"llama-server is running on port {port} but needs your --api-key.",
                    }
                continue
            except Exception:
                continue

        return {"running": False}

    def _is_endpoint_open(self, base_url: str) -> bool:
        try:
            parsed = urllib.parse.urlparse(base_url)
            host = parsed.hostname or "127.0.0.1"
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            with socket.create_connection((host, port), timeout=0.6):
                return True
        except Exception:
            return False

    def _find_gguf_near(self, exe_path: str) -> str:
        dirs = []
        if exe_path:
            dirs.append(Path(exe_path).parent)
        for sub in ("Models", "models", "Downloads", "Desktop", "llama.cpp"):
            p = Path.home() / sub
            if p.is_dir():
                dirs.append(p)
        for d in dirs:
            try:
                for p in d.glob("*.gguf"):
                    if p.is_file():
                        return str(p.resolve())
                for p in d.glob("*/*.gguf"):
                    if p.is_file():
                        return str(p.resolve())
            except Exception:
                continue
        return ""

    def pick_models_dir(self, provider_id: str) -> Dict[str, Any]:
        if not self._window:
            return {"ok": False, "error": "Window not ready"}
        try:
            dialog_type = getattr(webview, "FileDialog", None)
            mode = dialog_type.FOLDER if dialog_type else webview.FOLDER_DIALOG
            result = self._window.create_file_dialog(mode)
            if result and len(result) > 0:
                chosen = str(result[0])
                self.config.setdefault("models_dirs", {})[provider_id] = chosen
                save_config(self.config)
                return {"ok": True, "path": chosen}
            return {"ok": False, "cancelled": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def pick_gguf(self, provider_id: str) -> Dict[str, Any]:
        if not self._window:
            return {"ok": False, "error": "Window not ready"}
        try:
            dialog_type = getattr(webview, "FileDialog", None)
            mode = dialog_type.OPEN if dialog_type else webview.OPEN_DIALOG
            file_types = ("GGUF Model (*.gguf)", "All files (*.*)") if sys.platform.startswith("win") else ("All files (*.*)",)
            result = self._window.create_file_dialog(mode, file_types=file_types)
            if result and len(result) > 0:
                chosen = str(result[0])
                self.config.setdefault("gguf_paths", {})[provider_id] = chosen
                save_config(self.config)
                return {"ok": True, "path": chosen}
            return {"ok": False, "cancelled": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def launch_executable(self, provider_id: str) -> Dict[str, Any]:
        exe = (self.config.get("exe_paths", {}).get(provider_id) or "").strip()
        if not exe or not os.path.isfile(exe):
            return {"ok": False, "error": "Select a valid .exe file first."}
        base_url = (self.config.get("base_urls", {}).get(provider_id) or PROVIDERS[provider_id]["base_url"]).rstrip("/")
        if self._is_endpoint_open(base_url):
            return {"ok": True, "already_running": True}

        import shlex
        raw_args = (self.config.get("exe_args", {}).get(provider_id) or "").strip()
        if raw_args:
            try:
                args = shlex.split(raw_args, posix=not sys.platform.startswith("win"))
            except Exception:
                args = raw_args.split()
        elif provider_id == "llama_server":
            parsed = urllib.parse.urlparse(base_url)
            port = str(parsed.port or 8080)
            gguf = (self.config.get("gguf_paths", {}).get(provider_id) or "").strip()
            if not gguf or not os.path.isfile(gguf):
                gguf = self._find_gguf_near(exe)
                if gguf:
                    self.config.setdefault("gguf_paths", {})[provider_id] = gguf
                    save_config(self.config)
            mdir = (self.config.get("models_dirs", {}).get(provider_id) or "").strip()
            api_key = get_effective_key(self.config, provider_id)
            if mdir and os.path.isdir(mdir):
                args = ["--models-dir", mdir, "--port", port, "--jinja"]
            elif gguf:
                args = ["-m", gguf, "--port", port, "--jinja"]
            else:
                return {
                    "ok": False,
                    "error": "Select a .gguf model or a --models-dir folder in Settings → Local (or add flags in Launch arguments).",
                }
            if api_key:
                args += ["--api-key", api_key]
        else:
            args = []

        cmd = [exe] + args
        try:
            creation_flags = 0x00000010 if sys.platform.startswith("win") else 0  # CREATE_NEW_CONSOLE on Windows
            proc = subprocess.Popen(cmd, cwd=os.path.dirname(exe) or None, creationflags=creation_flags)
            self._local_procs[provider_id] = proc
            return {"ok": True, "pid": proc.pid}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _ensure_local_ready(self, provider_id: str, base_url: str) -> None:
        if self._is_endpoint_open(base_url):
            return
        self._emit("status", {"text": f"Starting {PROVIDERS[provider_id]['name']}…"})
        res = self.launch_executable(provider_id)
        if not res.get("ok"):
            raise RuntimeError(res.get("error") or f"Could not start {provider_id}.")
        # Wait up to 25 seconds for the local port to accept connections
        deadline = time.time() + 25
        while time.time() < deadline:
            if self._cancel_event.is_set():
                raise RuntimeError("Cancelled while starting local model.")
            if self._is_endpoint_open(base_url):
                return
            time.sleep(0.5)
        raise RuntimeError(
            f"{PROVIDERS[provider_id]['name']} was launched but isn't accepting connections at {base_url} yet. "
            "Check its console window for missing model or driver errors."
        )

    def pick_workspace(self) -> Dict[str, Any]:
        if not self._window:
            return {"ok": False, "error": "Window not ready"}
        try:
            dialog_type = getattr(webview, "FileDialog", None)
            mode = dialog_type.FOLDER if dialog_type else webview.FOLDER_DIALOG
            result = self._window.create_file_dialog(mode, directory=self.config.get("workspace", str(Path.cwd())))
            if result and len(result) > 0:
                chosen = str(result[0])
                self.config["workspace"] = chosen
                save_config(self.config)
                return {"ok": True, "workspace": chosen}
            return {"ok": False, "cancelled": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def test_connection(self, provider_id: str, base_url: str = "", api_key: str = "") -> Dict[str, Any]:
        meta = PROVIDERS.get(provider_id)
        if not meta:
            return {"ok": False, "error": f"Unknown provider: {provider_id}"}
        url_base = (base_url or self.config.get("base_urls", {}).get(provider_id) or meta["base_url"]).rstrip("/")
        key = (api_key or get_effective_key(self.config, provider_id)).strip()
        try:
            if meta["kind"] == "openai":
                headers = {"Authorization": f"Bearer {key}"} if key else {}
                res = call_json(f"{url_base}/models", headers=headers, timeout=8)
                models = [m.get("id") for m in res.get("data", []) if isinstance(m, dict) and m.get("id")]
                return {"ok": True, "models": models[:50], "message": f"{len(models)} model(s)"}
            if meta["kind"] == "anthropic":
                if not key:
                    return {"ok": False, "error": "Missing ANTHROPIC_API_KEY"}
                res = call_json(f"{url_base}/models", headers={"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout=10)
                models = [m.get("id") for m in res.get("data", []) if isinstance(m, dict) and m.get("id")]
                return {"ok": True, "models": models[:50], "message": f"{len(models)} model(s)"}
            if meta["kind"] == "gemini":
                if not key:
                    return {"ok": False, "error": "Missing GEMINI_API_KEY"}
                res = call_json(f"{url_base}/models?key={urllib.parse.quote(key)}", timeout=10)
                models = [m.get("name", "").replace("models/", "") for m in res.get("models", []) if isinstance(m, dict) and m.get("name")]
                return {"ok": True, "models": models[:50], "message": f"{len(models)} model(s)"}
            return {"ok": False, "error": "Unsupported provider"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def web_search_direct(self, query: str) -> str:
        return do_web_search(query)

    def clear_chat(self) -> Dict[str, Any]:
        with self._lock:
            self._history = []
        return {"ok": True}

    def save_chats(self, chats: Any) -> Dict[str, Any]:
        if isinstance(chats, list):
            self.config["chats"] = chats[:100]
            save_config(self.config)
        return {"ok": True}

    def stop_agent(self) -> Dict[str, Any]:
        # Force-cancel current loop and invalidate any in-flight model call
        self._run_id += 1
        self._cancel_event.set()
        self._running = False
        if self._pending_approval is not None:
            self._approval_result = False
            self._pending_approval.set()
        proc = self._active_proc
        if proc is not None and proc.poll() is None:
            try:
                if sys.platform.startswith("win"):
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
                else:
                    proc.kill()
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        self._active_proc = None
        return {"ok": True}

    def approve_command(self, approved: bool) -> Dict[str, Any]:
        if self._pending_approval is not None:
            self._approval_result = bool(approved)
            self._pending_approval.set()
        return {"ok": True}

    def send_message(self, prompt: str, provider_override: str = "", model_override: str = "") -> Dict[str, Any]:
        if not self.config.get("session"):
            return {"ok": False, "error": "Please sign in first."}
        prompt = (prompt or "").strip()
        if not prompt:
            return {"ok": False, "error": "Empty prompt"}
        if self._running:
            return {"ok": False, "error": "Already running"}
        provider_id = provider_override or self.config.get("provider", "openai")
        meta = PROVIDERS.get(provider_id)
        if not meta:
            return {"ok": False, "error": f"Unknown provider: {provider_id}"}
        if meta.get("local"):
            base_url = (self.config.get("base_urls", {}).get(provider_id) or meta["base_url"]).rstrip("/")
            if not self._is_endpoint_open(base_url):
                # Try auto-detecting a running llama-server from another terminal first
                detected = self.detect_running_llama()
                if not detected.get("running"):
                    if not (self.config.get("exe_paths", {}).get(provider_id) or "").strip():
                        return {"ok": False, "error": f"No running {meta['name']} found. Start it in a terminal or select its .exe to launch it."}
        if not get_effective_key(self.config, provider_id) and not meta.get("key_optional"):
            return {"ok": False, "error": f"{meta['label']} needs an API key. Click Get API key to open your account in the browser."}
        self._run_id += 1
        my_run = self._run_id
        self._cancel_event.clear()
        self._running = True
        threading.Thread(target=self._run_loop, args=(prompt, provider_id, model_override, my_run), daemon=True).start()
        return {"ok": True}

    def _run_loop(self, user_prompt: str, provider_id: str, model_override: str, run_id: int) -> None:
        meta = PROVIDERS[provider_id]
        base_url = (self.config.get("base_urls", {}).get(provider_id) or meta["base_url"]).rstrip("/")
        model = (model_override or self.config.get("models", {}).get(provider_id) or meta["default_model"]).strip()
        api_key = get_effective_key(self.config, provider_id)
        workspace = self.config.get("workspace") or str(Path.cwd())
        system_prompt = self.config.get("system_prompt") or DEFAULT_SYSTEM_PROMPT
        max_steps = int(self.config.get("max_steps") or 15)
        timeout_sec = int(self.config.get("timeout_sec") or 60)
        confirm = bool(self.config.get("confirm_commands", True))

        self._history.append({"role": "user", "text": user_prompt})
        self._emit("loop_start", {"provider": provider_id, "model": model})
        try:
            if meta.get("local"):
                if not self._is_endpoint_open(base_url):
                    self._ensure_local_ready(provider_id, base_url)
                if model in ("", "local-model", "default"):
                    probe = self.test_connection(provider_id, base_url, api_key)
                    if probe.get("ok") and probe.get("models"):
                        model = probe["models"][0]
                        self.config.setdefault("models", {})[provider_id] = model
                        save_config(self.config)
                        self._emit("status", {"text": f"Using {model}"})
                    elif not probe.get("ok"):
                        raise RuntimeError(probe.get("error") or "Failed to query /v1/models.")
            step = 0
            while step < max_steps:
                if self._cancel_event.is_set() or run_id != self._run_id:
                    break
                step += 1
                self._emit("thinking", {"step": step, "max_steps": max_steps})
                text, tool_calls = self._call_model(meta["kind"], base_url, model, api_key, system_prompt, self._history)
                if self._cancel_event.is_set() or run_id != self._run_id:
                    break
                if text:
                    self._emit("assistant_text", {"text": text, "step": step})
                self._history.append({"role": "assistant", "text": text, "tool_calls": tool_calls})
                if not tool_calls:
                    self._emit("loop_done", {"steps": step})
                    break

                results: List[Dict[str, Any]] = []
                for call in tool_calls:
                    if self._cancel_event.is_set() or run_id != self._run_id:
                        break
                    tname = call.get("name", "bash")
                    targs = call.get("args") or {"command": call.get("command", "")}
                    t0 = time.time()

                    if tname == "write_file":
                        rel = str(targs.get("path") or "").strip()
                        content = str(targs.get("content") or "")
                        label = f"write_file {rel}"
                        self._emit("tool_call", {"id": call["id"], "command": label, "step": step})
                        target = Path(rel) if os.path.isabs(rel) else (Path(workspace) / rel)
                        try:
                            target.parent.mkdir(parents=True, exist_ok=True)
                            target.write_text(content, encoding="utf-8")
                            out = f"Wrote {len(content)} chars to {target}"
                            code, err = 0, ""
                        except Exception as exc:
                            code, out, err = 1, "", str(exc)
                        ms = int((time.time() - t0) * 1000)
                        self._emit("tool_result", {"id": call["id"], "exit_code": code, "stdout": out, "stderr": err, "elapsed_ms": ms})
                        results.append({"id": call["id"], "output": out if code == 0 else f"ERROR: {err}"})
                        continue

                    if tname == "read_file":
                        rel = str(targs.get("path") or "").strip()
                        label = f"read_file {rel}"
                        self._emit("tool_call", {"id": call["id"], "command": label, "step": step})
                        target = Path(rel) if os.path.isabs(rel) else (Path(workspace) / rel)
                        try:
                            out = target.read_text(encoding="utf-8", errors="replace")[:12000]
                            code, err = 0, ""
                        except Exception as exc:
                            code, out, err = 1, "", str(exc)
                        ms = int((time.time() - t0) * 1000)
                        self._emit("tool_result", {"id": call["id"], "exit_code": code, "stdout": out, "stderr": err, "elapsed_ms": ms})
                        results.append({"id": call["id"], "output": out if code == 0 else f"ERROR: {err}"})
                        continue

                    if tname == "list_files":
                        rel = str(targs.get("path") or ".").strip()
                        label = f"list_files {rel}"
                        self._emit("tool_call", {"id": call["id"], "command": label, "step": step})
                        target = Path(rel) if os.path.isabs(rel) else (Path(workspace) / rel)
                        try:
                            entries = sorted([p.name + ("/" if p.is_dir() else "") for p in target.iterdir()])
                            out = "\n".join(entries) if entries else "(empty folder)"
                            code, err = 0, ""
                        except Exception as exc:
                            code, out, err = 1, "", str(exc)
                        ms = int((time.time() - t0) * 1000)
                        self._emit("tool_result", {"id": call["id"], "exit_code": code, "stdout": out, "stderr": err, "elapsed_ms": ms})
                        results.append({"id": call["id"], "output": out if code == 0 else f"ERROR: {err}"})
                        continue

                    if tname == "web_search":
                        q = str(targs.get("query") or "").strip()
                        self._emit("tool_call", {"id": call["id"], "command": f"web_search: {q}", "step": step})
                        out = do_web_search(q)
                        code = 1 if out.startswith("ERROR:") else 0
                        ms = int((time.time() - t0) * 1000)
                        self._emit("tool_result", {"id": call["id"], "exit_code": code, "stdout": out[:6000], "stderr": "" if code == 0 else out, "elapsed_ms": ms})
                        results.append({"id": call["id"], "output": out})
                        continue

                    if tname == "fetch_webpage":
                        u = str(targs.get("url") or "").strip()
                        self._emit("tool_call", {"id": call["id"], "command": f"fetch_webpage: {u}", "step": step})
                        out = do_fetch_webpage(u)
                        code = 1 if out.startswith("ERROR:") else 0
                        ms = int((time.time() - t0) * 1000)
                        self._emit("tool_result", {"id": call["id"], "exit_code": code, "stdout": out[:6000], "stderr": "" if code == 0 else out, "elapsed_ms": ms})
                        results.append({"id": call["id"], "output": out})
                        continue

                    if tname == "look_at_screen":
                        self._emit("tool_call", {"id": call["id"], "command": "look_at_screen()", "step": step})
                        try:
                            snap = self._window.evaluate_js("window.__decodeScreen ? window.__decodeScreen() : 'Screen unavailable'") if self._window else "No window"
                            out = str(snap or "No screen data")
                            code, err = 0, ""
                        except Exception as exc:
                            code, out, err = 1, "", str(exc)
                        ms = int((time.time() - t0) * 1000)
                        self._emit("tool_result", {"id": call["id"], "exit_code": code, "stdout": out[:6000], "stderr": err, "elapsed_ms": ms})
                        results.append({"id": call["id"], "output": out if code == 0 else f"ERROR: {err}"})
                        continue

                    if tname == "move_cursor":
                        x = int(targs.get("x", 0))
                        y = int(targs.get("y", 0))
                        lbl = str(targs.get("label") or "Flame")
                        click = bool(targs.get("click", False))
                        self._emit("tool_call", {"id": call["id"], "command": f"move_cursor({x}, {y}, click={click})", "step": step})
                        self._emit("cursor_move", {"x": x, "y": y, "label": lbl, "click": click})
                        out = f"Moved Flame cursor to ({x}, {y})" + (" and clicked." if click else ".")
                        ms = int((time.time() - t0) * 1000)
                        self._emit("tool_result", {"id": call["id"], "exit_code": 0, "stdout": out, "stderr": "", "elapsed_ms": ms})
                        results.append({"id": call["id"], "output": out})
                        continue

                    # Default: bash command
                    cmd = str(targs.get("command") or call.get("command") or "")
                    self._emit("tool_call", {"id": call["id"], "command": cmd, "step": step})
                    if confirm:
                        ev = threading.Event()
                        self._pending_approval = ev
                        self._approval_result = False
                        self._emit("approval_needed", {"id": call["id"], "command": cmd})
                        ev.wait()
                        self._pending_approval = None
                        if not self._approval_result:
                            msg = "Command denied by user."
                            self._emit("tool_result", {"id": call["id"], "exit_code": 126, "stdout": "", "stderr": msg, "denied": True})
                            results.append({"id": call["id"], "output": msg})
                            continue
                    code, out, err = self._run_bash(cmd, workspace, timeout_sec)
                    ms = int((time.time() - t0) * 1000)
                    combined = f"EXIT_CODE: {code}\nSTDOUT:\n{out}\nSTDERR:\n{err}".strip()[:12000]
                    self._emit("tool_result", {"id": call["id"], "exit_code": code, "stdout": out[:8000], "stderr": err[:4000], "elapsed_ms": ms})
                    results.append({"id": call["id"], "output": combined})
                self._history.append({"role": "tool_results", "results": results})
            else:
                self._emit("error", {"text": f"Stopped after reaching max steps ({max_steps})."})
                self._emit("loop_done", {"steps": step})
        except Exception as exc:
            self._emit("error", {"text": str(exc)})
            self._emit("loop_done", {"steps": 0, "error": True})
        finally:
            if run_id == self._run_id:
                self._running = False
                self._pending_approval = None

    def _run_bash(self, cmd: str, cwd: str, timeout_sec: int) -> Tuple[int, str, str]:
        first_tok = (cmd.strip().split() or [""])[0].lower().rstrip(";")
        if first_tok in ("nano", "vim", "vi", "emacs", "pico", "notepad"):
            return (
                127,
                "",
                f"'{first_tok}' is an interactive editor and is not available in this shell. "
                "Do NOT use nano/vim/notepad. Create or edit the file directly using Python "
                "(e.g. python -c \"open('file', 'w').write(...)\") or PowerShell Set-Content.",
            )
        cmd = normalize_shell_cmd(cmd)
        target = cwd if os.path.isdir(cwd) else str(Path.cwd())
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        try:
            p = subprocess.Popen(
                cmd, shell=True, cwd=target, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace",
            )
            self._active_proc = p
            out, err = p.communicate(timeout=timeout_sec)
            return p.returncode, out or "", err or ""
        except subprocess.TimeoutExpired:
            if self._active_proc is not None:
                try:
                    self._active_proc.kill()
                except Exception:
                    pass
            return 124, "", f"Timed out after {timeout_sec}s."
        except Exception as exc:
            return 1, "", str(exc)
        finally:
            self._active_proc = None

    def _call_model(
        self, kind: str, base_url: str, model: str, api_key: str, system_prompt: str, history: List[Dict[str, Any]]
    ) -> Tuple[str, List[Dict[str, str]]]:
        if kind == "anthropic":
            return self._call_anthropic(base_url, model, api_key, system_prompt, history)
        if kind == "gemini":
            return self._call_gemini(base_url, model, api_key, system_prompt, history)
        return self._call_openai(base_url, model, api_key, system_prompt, history)

    def _call_openai(
        self, base_url: str, model: str, api_key: str, system_prompt: str, history: List[Dict[str, Any]]
    ) -> Tuple[str, List[Dict[str, str]]]:
        msgs: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for t in history:
            if t["role"] == "user":
                msgs.append({"role": "user", "content": t["text"]})
            elif t["role"] == "assistant":
                m: Dict[str, Any] = {"role": "assistant", "content": t.get("text") or ""}
                if t.get("tool_calls"):
                    m["tool_calls"] = [
                        {"id": tc["id"], "type": "function", "function": {"name": tc.get("name", "bash"), "arguments": json.dumps(tc.get("args", {"command": tc.get("command", "")}))}}
                        for tc in t["tool_calls"]
                    ]
                msgs.append(m)
            elif t["role"] == "tool_results":
                for r in t["results"]:
                    msgs.append({"role": "tool", "tool_call_id": r["id"], "content": r["output"]})
        payload = {
            "model": model,
            "messages": msgs,
            "tools": OPENAI_TOOLS,
            "tool_choice": "auto",
        }
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        data = call_json(f"{base_url}/chat/completions", method="POST", headers=headers, payload=payload)
        msg = (data.get("choices") or [{}])[0].get("message") or {}
        text = msg.get("content") or ""
        if isinstance(text, list):
            text = "\n".join(p.get("text", "") for p in text if isinstance(p, dict))
        calls: List[Dict[str, str]] = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            fname = (fn.get("name") or "").strip()
            raw = fn.get("arguments") or "{}"
            try:
                args = json.loads(raw) if isinstance(raw, str) else (raw if isinstance(raw, dict) else {})
            except Exception:
                args = {"command": str(raw).strip()} if fname == "bash" else {}
            if fname in ("bash", "write_file", "read_file", "list_files", "web_search", "fetch_webpage", "look_at_screen", "move_cursor"):
                calls.append({
                    "id": tc.get("id") or f"call_{uuid.uuid4().hex[:8]}",
                    "name": fname,
                    "args": args,
                    "command": str(args.get("command") or ""),
                })
        if not calls and "<tool_call>" in text:
            for cid, cmd in extract_fallback_tool_call(text):
                calls.append({"id": cid, "command": cmd})
            text = re.sub(r"<tool_call>.*?</tool_call>", "", text, flags=re.S).strip()
        return text.strip(), calls

    def _call_anthropic(
        self, base_url: str, model: str, api_key: str, system_prompt: str, history: List[Dict[str, Any]]
    ) -> Tuple[str, List[Dict[str, str]]]:
        msgs: List[Dict[str, Any]] = []
        for t in history:
            if t["role"] == "user":
                msgs.append({"role": "user", "content": t["text"]})
            elif t["role"] == "assistant":
                blocks: List[Dict[str, Any]] = []
                if t.get("text"):
                    blocks.append({"type": "text", "text": t["text"]})
                for tc in t.get("tool_calls") or []:
                    blocks.append({"type": "tool_use", "id": tc["id"], "name": "bash", "input": {"command": tc["command"]}})
                msgs.append({"role": "assistant", "content": blocks or [{"type": "text", "text": ""}]})
            elif t["role"] == "tool_results":
                msgs.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": r["id"], "content": r["output"]} for r in t["results"]]})
        payload = {
            "model": model, "max_tokens": 4096, "system": system_prompt, "messages": msgs,
            "tools": [{"name": "bash", "description": BASH_TOOL_DESCRIPTION, "input_schema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}],
        }
        data = call_json(f"{base_url}/messages", method="POST", headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"}, payload=payload)
        texts, calls = [], []
        for b in data.get("content") or []:
            if b.get("type") == "text":
                texts.append(b.get("text", ""))
            elif b.get("type") == "tool_use" and b.get("name") == "bash":
                cmd = str((b.get("input") or {}).get("command") or "").strip()
                if cmd:
                    calls.append({"id": b.get("id") or f"toolu_{uuid.uuid4().hex[:8]}", "command": cmd})
        return "\n".join(texts).strip(), calls

    def _call_gemini(
        self, base_url: str, model: str, api_key: str, system_prompt: str, history: List[Dict[str, Any]]
    ) -> Tuple[str, List[Dict[str, str]]]:
        contents: List[Dict[str, Any]] = []
        for t in history:
            if t["role"] == "user":
                contents.append({"role": "user", "parts": [{"text": t["text"]}]})
            elif t["role"] == "assistant":
                parts: List[Dict[str, Any]] = []
                if t.get("text"):
                    parts.append({"text": t["text"]})
                for tc in t.get("tool_calls") or []:
                    parts.append({"functionCall": {"name": "bash", "args": {"command": tc["command"]}}})
                contents.append({"role": "model", "parts": parts or [{"text": ""}]})
            elif t["role"] == "tool_results":
                contents.append({"role": "user", "parts": [{"functionResponse": {"name": "bash", "response": {"output": r["output"]}}} for r in t["results"]]})
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "tools": [{"functionDeclarations": [{"name": "bash", "description": BASH_TOOL_DESCRIPTION, "parameters": {"type": "OBJECT", "properties": {"command": {"type": "STRING"}}, "required": ["command"]}}]}],
        }
        url = f"{base_url}/models/{urllib.parse.quote(model)}:generateContent?key={urllib.parse.quote(api_key)}"
        data = call_json(url, method="POST", payload=payload)
        parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        texts, calls = [], []
        for p in parts:
            if "text" in p:
                texts.append(p["text"])
            elif "functionCall" in p and p["functionCall"].get("name") == "bash":
                cmd = str((p["functionCall"].get("args") or {}).get("command") or "").strip()
                if cmd:
                    calls.append({"id": f"gcall_{uuid.uuid4().hex[:8]}", "command": cmd})
        return "\n".join(texts).strip(), calls


def main() -> None:
    bridge = AgentBridge()
    window = webview.create_window(
        title="Flame",
        html=APP_UI,
        js_api=bridge,
        width=1180,
        height=760,
        min_size=(760, 520),
        background_color="#131314",
    )
    bridge.attach_window(window)
    webview.start(debug=False)


if __name__ == "__main__":
    main()