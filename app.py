#!/usr/bin/env python3
"""
Claude Code Chatbot - Backend mit MCP Integration
==================================================
Ein Chatbot mit Claude Agent SDK und MCP Tools aus .mcp.json.

Architektur mit MCP:
--------------------
    Browser     Flask      Claude SDK     MCP Server      Claude
       │          │            │              │             │
       │──POST───▶│            │              │             │
       │          │──query()──▶│              │             │
       │          │            │──────────────┼────────────▶│
       │          │            │              │◀───tool?────│
       │          │            │◀─────────────┼─────────────│
       │          │            │──execute()──▶│             │
       │          │            │◀──result─────│             │
       │          │            │──────────────┼────────────▶│
       │          │            │◀─────────────┼─────────────│
       │◀──JSON───│◀───────────│              │             │

Autor: Aaron (erstellt mit Claude)
Datum: Januar 2026
"""

import asyncio
import json
import os
from flask import Flask, render_template, request, jsonify
from collections import defaultdict
import uuid
from pathlib import Path

# Claude Agent SDK
from claude_agent_sdk import (
    ClaudeAgentOptions,
    ClaudeSDKClient,
    AssistantMessage,
    TextBlock,
    ToolUseBlock,
    ResultMessage,
    PermissionResultAllow,
    ToolPermissionContext,
)

# AUSKOMMENTIERT: tools.py Import nicht mehr nötig
# MCP Server werden jetzt aus .mcp.json geladen statt aus Python-Code
# from tools import create_tools_server, TOOL_NAMES

# Flask App
app = Flask(__name__)

# Pfad zur MCP-Konfigurationsdatei
MCP_CONFIG_PATH = Path(__file__).parent / ".mcp.json"


# ============================================================================
# PERMISSION CALLBACK
# ============================================================================

async def allow_all_tools(
    tool_name: str,
    tool_input: dict,
    context: ToolPermissionContext
) -> PermissionResultAllow:
    """
    Callback der alle Tool-Aufrufe automatisch genehmigt.

    ACHTUNG: Nur verwenden wenn du den MCP Servern vertraust!
    In Produktion solltest du hier filtern welche Tools erlaubt sind.
    """
    print(f"    [Permission] Erlaube Tool: {tool_name}")
    return PermissionResultAllow()

# ============================================================================
# SESSION MANAGEMENT (für Multi-Turn Conversations)
# ============================================================================

# In-Memory Session Storage (in Produktion: Redis/DB)
# Speichert Konversationshistorie pro Session
conversation_history: dict[str, list[dict]] = defaultdict(list)


# ============================================================================
# MCP SERVER & KONFIGURATION
# ============================================================================

def get_agent_options() -> ClaudeAgentOptions:
    """
    Erstellt Agent-Optionen mit MCP Servern aus .mcp.json.

    Die MCP Server werden aus der Konfigurationsdatei geladen,
    nicht mehr aus Python-Code (tools.py).
    """
    # AUSKOMMENTIERT: In-Process MCP Server nicht mehr nötig
    # tools_server = create_tools_server()

    # Home-Verzeichnis des Users (portabel)
    home_dir = os.path.expanduser("~")

    # Settings für erweiterten Dateizugriff auf das gesamte Home-Verzeichnis
    # Dies umgeht die Sandbox-Einschränkung der Claude Code CLI
    custom_settings = {
        "permissions": {
            "additionalDirectories": [home_dir]
        }
    }

    return ClaudeAgentOptions(
        # Modell explizit setzen
        model="claude-opus-4-5",

        # MCP Server aus .mcp.json laden
        # Die CLI liest die Datei und startet die Server als Subprocesses
        mcp_servers=str(MCP_CONFIG_PATH),

        # Working Directory auf Home setzen
        cwd=home_dir,

        # Zusätzliche erlaubte Verzeichnisse
        add_dirs=[home_dir],

        # Settings als JSON-String übergeben
        # Ermöglicht Zugriff auf das gesamte Home-Verzeichnis
        settings=json.dumps(custom_settings),

        # Tool-Permission Callback: Genehmigt alle Tool-Aufrufe automatisch
        # Das ist zuverlässiger als permission_mode, da es direkt im SDK greift
        # ACHTUNG: Nur verwenden wenn du den MCP Servern vertraust!
        can_use_tool=allow_all_tools,

        # AUSKOMMENTIERT: allowed_tools nicht mehr nötig
        # Bei externer .mcp.json werden alle Tools der konfigurierten Server erlaubt
        # allowed_tools=TOOL_NAMES,

        # System-Prompt (angepasst für externe MCP Server)
        system_prompt="""Du bist ein freundlicher, hilfreicher Assistent.

Du hast Zugriff auf drei MCP Server mit verschiedenen Tools:

1. NOTES SERVER (für Apple Notes):
   - Notizen auflisten, suchen, lesen, erstellen

2. IMESSAGE SERVER (für Apple Nachrichten):
   - Nachrichten senden und lesen
   - Kontakte durchsuchen

3. FILESYSTEM SERVER (für Dateien):
   - Dateien lesen, schreiben, auflisten
   - Verzeichnisse durchsuchen

WICHTIG:
- Wenn der User nach "Notizen" oder "Notes" fragt → Notes-Tools
- Wenn der User nach "Nachrichten", "iMessage" oder "SMS" fragt → iMessage-Tools
- Für Dateien → Filesystem-Tools

Antworte auf Deutsch wenn der User Deutsch spricht.
Halte deine Antworten kurz und hilfreich.""",

        # Mehr Turns für Tool-Chains
        max_turns=5,
    )


# ============================================================================
# ROUTEN
# ============================================================================

@app.route('/')
def index():
    """Hauptseite."""
    return render_template('index.html')


@app.route('/chat', methods=['POST'])
def chat():
    """
    Chat-Endpoint mit MCP Tool Support und Multi-Turn Conversations.

    Erwartet JSON:
        {
            "message": "User Nachricht",
            "session_id": "optional-session-id"  // für Multi-Turn
        }

    Returns JSON:
        {
            "response": "Claude's Antwort",
            "tools_used": [...],
            "session_id": "session-id"
        }
    """
    data = request.get_json()

    if not data or 'message' not in data:
        return jsonify({'error': 'Keine Nachricht angegeben'}), 400

    user_message = data['message'].strip()

    if not user_message:
        return jsonify({'error': 'Leere Nachricht'}), 400

    # Session ID für Multi-Turn (optional)
    session_id = data.get('session_id') or str(uuid.uuid4())

    try:
        # Async Query ausführen
        result = asyncio.run(query_claude_with_tools(user_message, session_id))
        result['session_id'] = session_id
        return jsonify(result)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            'error': 'Fehler bei der Anfrage',
            'details': str(e)
        }), 500


@app.route('/chat/reset', methods=['POST'])
def reset_chat():
    """
    Setzt eine Chat-Session zurück.

    Erwartet JSON:
        {"session_id": "session-id"}
    """
    data = request.get_json()
    session_id = data.get('session_id') if data else None

    if session_id and session_id in conversation_history:
        del conversation_history[session_id]
        return jsonify({'status': 'ok', 'message': 'Session zurückgesetzt'})

    return jsonify({'status': 'ok', 'message': 'Keine Session gefunden'})


# AUSKOMMENTIERT: /tools Endpoint nicht mehr nötig
# Die Tools werden jetzt dynamisch aus .mcp.json geladen
# und sind nicht mehr hardcoded in Python
#
# @app.route('/tools', methods=['GET'])
# def get_tools():
#     """
#     Endpoint: Verfügbare Tools auflisten.
#     """
#     tools_info = [
#         {
#             "name": "add_note",
#             "description": "Notizen speichern",
#             "params": {"content": "str", "tags": "list"}
#         },
#         ...
#     ]
#     return jsonify({"tools": tools_info})


# ============================================================================
# CLAUDE QUERY FUNKTIONEN
# ============================================================================

async def query_claude_with_tools(prompt: str, session_id: str) -> dict:
    """
    Query mit MCP Tool Support und Multi-Turn Conversation.

    Args:
        prompt: Die User-Nachricht
        session_id: Session ID für Konversationshistorie

    Returns:
        Dict mit response, tools_used, history_length
    """
    response_text = ""
    tools_used = []

    # Agent-Optionen holen (mit MCP Servern aus .mcp.json)
    options = get_agent_options()

    # ClaudeSDKClient für saubere Verbindungsverwaltung
    async with ClaudeSDKClient(options=options) as client:

        # Bisherige Konversation wiedergeben (Multi-Turn)
        history = conversation_history[session_id]
        for msg in history:
            if msg['role'] == 'user':
                await client.query(msg['content'])
                # Antworten konsumieren aber nicht speichern
                async for _ in client.receive_response():
                    pass

        # Neue Nachricht senden
        await client.query(prompt)

        # Antwort empfangen
        async for message in client.receive_response():
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        response_text += block.text
                    elif isinstance(block, ToolUseBlock):
                        tools_used.append({
                            "name": block.name,
                            "input": block.input
                        })

    # Konversation speichern
    conversation_history[session_id].append({
        'role': 'user',
        'content': prompt
    })
    conversation_history[session_id].append({
        'role': 'assistant',
        'content': response_text
    })

    # History begrenzen (letzte 20 Nachrichten)
    if len(conversation_history[session_id]) > 20:
        conversation_history[session_id] = conversation_history[session_id][-20:]

    return {
        "response": response_text,
        "tools_used": tools_used,
        "history_length": len(conversation_history[session_id])
    }


# ============================================================================
# MAIN
# ============================================================================

if __name__ == '__main__':
    # Prüfen ob .mcp.json existiert
    if not MCP_CONFIG_PATH.exists():
        print(f"""
    ⚠️  WARNUNG: {MCP_CONFIG_PATH} nicht gefunden!

    Erstelle eine .mcp.json Datei mit deinen MCP Servern, z.B.:

    {{
      "mcpServers": {{
        "filesystem": {{
          "command": "npx",
          "args": ["-y", "@modelcontextprotocol/server-filesystem", "/Users/aaron"]
        }}
      }}
    }}
        """)
    else:
        print(f"    MCP Config: {MCP_CONFIG_PATH}")

    print(f"""
    ╔═══════════════════════════════════════════════════════════════╗
    ║        Claude Code Chatbot - Mit MCP Tools                    ║
    ╠═══════════════════════════════════════════════════════════════╣
    ║  Server: http://localhost:5001                                ║
    ║  PID:    {os.getpid():<54}║
    ║                                                               ║
    ║  MCP Server werden aus .mcp.json geladen                      ║
    ║                                                               ║
    ║  Features:                                                    ║
    ║  • Multi-Turn Conversations (mit Session-ID)                  ║
    ║  • MCP Tool Integration via .mcp.json                         ║
    ╚═══════════════════════════════════════════════════════════════╝
    """)

    # Debug-Modus deaktivieren für stabileren Betrieb
    # (Flask Reloader kann Probleme mit asyncio verursachen)
    app.run(host='0.0.0.0', port=5001, debug=False)
