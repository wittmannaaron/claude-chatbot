# Claude Code Chatbot - Agent SDK + MCP Demo

Ein Chatbot mit **Claude Agent SDK** und **MCP Tools** (Model Context Protocol).
Keine direkten API-Aufrufe nötig - dein **Max Plan** wird für die Authentifizierung verwendet.

## 🏗️ Architektur

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        CHATBOT ARCHITEKTUR                                  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   Browser         Flask           Claude SDK        MCP Server     Claude   │
│   (HTML)         (app.py)                          (tools.py)               │
│      │              │                │                 │             │      │
│      │──POST /chat─▶│                │                 │             │      │
│      │              │──query()──────▶│                 │             │      │
│      │              │                │────────────────────────────▶│      │
│      │              │                │                 │  tool_use  │      │
│      │              │                │◀────────────────────────────│      │
│      │              │                │                 │             │      │
│      │              │                │──execute_tool──▶│             │      │
│      │              │                │◀──result────────│             │      │
│      │              │                │                 │             │      │
│      │              │                │────────────────────────────▶│      │
│      │              │                │◀────────────────────────────│      │
│      │◀──JSON───────│◀───────────────│                 │             │      │
│                                                                             │
│   Schlüssel:                                                                │
│   - Keine API-Keys im Code                                                  │
│   - Max Plan Auth über Claude Code CLI                                      │
│   - MCP Server läuft In-Process (kein separater Prozess)                    │
│   - Tools werden automatisch von Claude aufgerufen                          │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

## 🛠️ Verfügbare MCP Tools

| Tool | Beschreibung | Parameter |
|------|--------------|-----------|
| `add_note` | Notizen speichern | `content`, `tags` |
| `list_notes` | Alle Notizen anzeigen | - |
| `search_notes` | Notizen durchsuchen | `query` |
| `delete_note` | Notiz löschen | `note_id` |
| `get_current_time` | Aktuelle Zeit | - |
| `list_directory` | Dateien auflisten | `path` |

## 📋 Voraussetzungen

1. **Python 3.10+**
2. **Node.js** (für Claude Code CLI)
3. **Claude Code CLI** installiert und authentifiziert
4. **Anthropic Max Plan**

### Claude Code Setup

```bash
# Installieren
curl -fsSL https://claude.ai/install.sh | sh

# Authentifizieren (öffnet Browser)
claude
```

## 🚀 Installation

```bash
cd /path/to/claude-chatbot

# Virtual Environment
python3 -m venv venv
source venv/bin/activate

# Dependencies
pip install -r requirements.txt
```

## ▶️ Starten

```bash
python app.py
```

Öffne http://localhost:5000

## 📁 Dateien

```
claude-chatbot/
├── app.py              # Flask Backend mit MCP Integration
├── tools.py            # MCP Tool-Definitionen
├── templates/
│   └── index.html      # Chat Frontend
├── requirements.txt    # Dependencies
└── README.md           # Diese Datei
```

## 💡 Wie MCP Tools funktionieren

### 1. Tool definieren (tools.py)

```python
from claude_agent_sdk import tool

@tool(
    name="add_note",
    description="Speichert eine Notiz für den Benutzer",
    schema={"content": str, "tags": list}
)
async def add_note(args: dict) -> dict:
    # Deine Logik hier
    return {
        "content": [{"type": "text", "text": "Notiz gespeichert!"}]
    }
```

### 2. MCP Server erstellen

```python
from claude_agent_sdk import create_sdk_mcp_server

server = create_sdk_mcp_server(
    name="my-tools",
    version="1.0.0",
    tools=[add_note, list_notes, ...]
)
```

### 3. In Agent-Optionen registrieren

```python
from claude_agent_sdk import ClaudeAgentOptions

options = ClaudeAgentOptions(
    mcp_servers={"my-tools": server},
    allowed_tools=["mcp__my-tools__add_note", ...]
)
```

### 4. Claude ruft Tools automatisch auf

```
User: "Speichere: Milch kaufen"

Claude denkt: "User will etwas speichern → add_note Tool passt"
Claude ruft: add_note(content="Milch kaufen")
Tool gibt zurück: "✅ Notiz gespeichert"
Claude antwortet: "Ich habe die Notiz gespeichert!"
```

## 🧪 Tools testen (standalone)

```bash
# Direkt tools.py ausführen für Tests
python tools.py
```

## 📝 Beispiel-Dialoge

**Notizen:**
```
User: Speichere dass ich morgen um 10 einen Termin habe
Bot:  ✅ Notiz #1 gespeichert: "morgen um 10 Termin"

User: Zeige meine Notizen
Bot:  📝 Deine Notizen:
      • #1: morgen um 10 Termin
```

**Zeit:**
```
User: Wie spät ist es?
Bot:  🕐 Aktuelles Datum und Uhrzeit: Sonntag, 26. Januar 2026, 11:30:45 Uhr
```

**Dateien:**
```
User: Was ist in meinem Home-Ordner?
Bot:  📁 Inhalt von /Users/aaron:
      📂 Documents/
      📂 Projects/
      📄 .zshrc (2.1 KB)
      ...
```

## 🔧 Eigene Tools hinzufügen

1. In `tools.py` neues Tool mit `@tool` Decorator definieren
2. Tool zur `create_tools_server()` Liste hinzufügen
3. Tool-Name zu `TOOL_NAMES` Liste hinzufügen
4. Server neu starten

## ⚠️ Wichtige Hinweise

- **Sicherheit**: Die Tools haben Dateisystem-Zugriff. In Produktion Pfade validieren!
- **Latenz**: Subprocess-Spawn hat ~1-2s Overhead
- **State**: Notizen sind In-Memory und gehen beim Neustart verloren
- **Max Plan**: Keine zusätzlichen Token-Kosten, aber Rate Limits beachten

## 📖 Weiterführende Docs

- [Claude Agent SDK Python](https://github.com/anthropics/claude-agent-sdk-python)
- [Claude Code CLI Docs](https://code.claude.com/docs)
- [MCP Protokoll](https://modelcontextprotocol.io)

## 📜 Lizenz

MIT
