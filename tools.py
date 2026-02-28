#!/usr/bin/env python3
"""
MCP Server für den Claude Chatbot
=================================
Ein In-Process MCP Server, der dem Chatbot zusätzliche Fähigkeiten gibt.

Was ist MCP (Model Context Protocol)?
-------------------------------------
MCP ist ein Protokoll, das es LLMs ermöglicht, mit externen Tools zu kommunizieren.
Statt API-Calls hardcoded einzubauen, definierst du Tools, die Claude
selbstständig aufrufen kann, wenn es sie für sinnvoll hält.

    User: "Speichere dass ich morgen einen Termin habe"
    Claude: *erkennt Intent* → *ruft add_note Tool auf* → "Notiz gespeichert!"

Architektur:
------------
    Claude Agent SDK
           │
           ▼
    ┌──────────────┐
    │  MCP Server  │  ← In-Process (kein separater Prozess!)
    │   (tools.py) │
    ├──────────────┤
    │ @tool("add_note")     │
    │ @tool("list_notes")   │
    │ @tool("get_weather")  │
    │ @tool("list_files")   │
    └──────────────┘

Autor: Aaron (erstellt mit Claude)
Datum: Januar 2026
"""

from typing import Any
import os
import json
from datetime import datetime
from pathlib import Path

# Claude Agent SDK Imports
from claude_agent_sdk import (
    tool,                      # Decorator für Tool-Definition
    create_sdk_mcp_server,     # Factory für MCP Server
)

# ============================================================================
# DATENSPEICHER (In-Memory für Demo, könnte SQLite sein)
# ============================================================================

class NotesStore:
    """
    Einfacher Notizen-Speicher.
    In einer echten App würde das in einer Datenbank liegen.
    """
    def __init__(self):
        self.notes: list[dict] = []
        self._id_counter = 0
    
    def add(self, content: str, tags: list[str] = None) -> dict:
        """Notiz hinzufügen."""
        self._id_counter += 1
        note = {
            'id': self._id_counter,
            'content': content,
            'tags': tags or [],
            'created_at': datetime.now().isoformat(),
        }
        self.notes.append(note)
        return note
    
    def list_all(self) -> list[dict]:
        """Alle Notizen auflisten."""
        return self.notes
    
    def search(self, query: str) -> list[dict]:
        """Notizen durchsuchen."""
        query = query.lower()
        return [
            n for n in self.notes 
            if query in n['content'].lower() or 
               any(query in t.lower() for t in n['tags'])
        ]
    
    def delete(self, note_id: int) -> bool:
        """Notiz löschen."""
        for i, note in enumerate(self.notes):
            if note['id'] == note_id:
                self.notes.pop(i)
                return True
        return False


# Globale Instanz (wird zwischen Requests geteilt)
notes_store = NotesStore()


# ============================================================================
# TOOL DEFINITIONEN
# ============================================================================

# Die @tool Decorator Syntax (positionale Argumente!):
# @tool("name", "description", {"param": type, ...})
#
# - name: Wie Claude das Tool kennt
# - description: Erklärt wann/wofür das Tool genutzt werden soll
# - input_schema: Parameter-Definition (wird für Validierung genutzt)


@tool(
    "add_note",
    "Speichert eine Notiz für den Benutzer. Nutze dieses Tool wenn der User etwas speichern, merken oder notieren möchte.",
    {"content": str, "tags": list}
)
async def add_note(args: dict[str, Any]) -> dict[str, Any]:
    """
    Tool: Notiz hinzufügen
    
    Args (von Claude übergeben):
        content: Der Notiztext
        tags: Optionale Liste von Tags
    
    Returns:
        MCP Response Format mit content-Block
    """
    content = args.get("content", "")
    tags = args.get("tags", [])
    
    if not content:
        return {
            "content": [{"type": "text", "text": "Fehler: Kein Inhalt angegeben"}],
            "is_error": True
        }
    
    # Notiz speichern
    note = notes_store.add(content, tags)
    
    # Erfolgsantwort
    tags_str = f" (Tags: {', '.join(tags)})" if tags else ""
    return {
        "content": [{
            "type": "text",
            "text": f"✅ Notiz #{note['id']} gespeichert{tags_str}: \"{content}\""
        }]
    }


@tool(
    "list_notes",
    "Listet alle gespeicherten Notizen auf. Nutze dieses Tool wenn der User seine Notizen sehen möchte.",
    {}
)
async def list_notes(args: dict[str, Any]) -> dict[str, Any]:
    """
    Tool: Alle Notizen auflisten
    """
    notes = notes_store.list_all()
    
    if not notes:
        return {
            "content": [{"type": "text", "text": "📝 Keine Notizen vorhanden."}]
        }
    
    # Notizen formatieren
    lines = ["📝 **Deine Notizen:**", ""]
    for note in notes:
        tags_str = f" [{', '.join(note['tags'])}]" if note['tags'] else ""
        lines.append(f"• #{note['id']}: {note['content']}{tags_str}")
    
    return {
        "content": [{"type": "text", "text": "\n".join(lines)}]
    }


@tool(
    "search_notes",
    "Durchsucht Notizen nach einem Suchbegriff. Nutze dieses Tool wenn der User nach einer bestimmten Notiz sucht.",
    {"query": str}
)
async def search_notes(args: dict[str, Any]) -> dict[str, Any]:
    """
    Tool: Notizen durchsuchen
    """
    query = args.get("query", "")
    
    if not query:
        return {
            "content": [{"type": "text", "text": "Fehler: Kein Suchbegriff angegeben"}],
            "is_error": True
        }
    
    results = notes_store.search(query)
    
    if not results:
        return {
            "content": [{"type": "text", "text": f"🔍 Keine Notizen gefunden für: \"{query}\""}]
        }
    
    lines = [f"🔍 **Suchergebnisse für \"{query}\":**", ""]
    for note in results:
        lines.append(f"• #{note['id']}: {note['content']}")
    
    return {
        "content": [{"type": "text", "text": "\n".join(lines)}]
    }


@tool(
    "delete_note",
    "Löscht eine Notiz anhand ihrer ID. Nutze dieses Tool wenn der User eine Notiz entfernen möchte.",
    {"note_id": int}
)
async def delete_note(args: dict[str, Any]) -> dict[str, Any]:
    """
    Tool: Notiz löschen
    """
    note_id = args.get("note_id")
    
    if note_id is None:
        return {
            "content": [{"type": "text", "text": "Fehler: Keine Notiz-ID angegeben"}],
            "is_error": True
        }
    
    if notes_store.delete(note_id):
        return {
            "content": [{"type": "text", "text": f"🗑️ Notiz #{note_id} wurde gelöscht."}]
        }
    else:
        return {
            "content": [{"type": "text", "text": f"Fehler: Notiz #{note_id} nicht gefunden."}],
            "is_error": True
        }


@tool(
    "get_current_time",
    "Gibt das aktuelle Datum und die Uhrzeit zurück. Nutze dieses Tool wenn der User nach der Zeit fragt.",
    {}
)
async def get_current_time(args: dict[str, Any]) -> dict[str, Any]:
    """
    Tool: Aktuelle Zeit abrufen
    
    Beispiel für ein einfaches Tool ohne Parameter.
    """
    now = datetime.now()
    
    return {
        "content": [{
            "type": "text",
            "text": f"🕐 Aktuelles Datum und Uhrzeit: {now.strftime('%A, %d. %B %Y, %H:%M:%S Uhr')}"
        }]
    }


@tool(
    "list_directory",
    "Listet Dateien in einem Verzeichnis auf. Nutze dieses Tool wenn der User Dateien in einem Ordner sehen möchte.",
    {"path": str}
)
async def list_directory(args: dict[str, Any]) -> dict[str, Any]:
    """
    Tool: Verzeichnis auflisten
    
    Zeigt wie man mit dem Dateisystem interagieren kann.
    ACHTUNG: In Produktion sollten Pfade validiert werden!
    """
    path = args.get("path", ".")
    
    try:
        # Pfad auflösen und validieren
        dir_path = Path(path).expanduser().resolve()
        
        # Sicherheitscheck: Nur bestimmte Verzeichnisse erlauben
        # In Produktion: Whitelist von erlaubten Pfaden
        allowed_roots = [Path.home(), Path("/tmp")]
        if not any(str(dir_path).startswith(str(root)) for root in allowed_roots):
            return {
                "content": [{"type": "text", "text": f"⚠️ Zugriff auf {dir_path} nicht erlaubt."}],
                "is_error": True
            }
        
        if not dir_path.exists():
            return {
                "content": [{"type": "text", "text": f"❌ Verzeichnis nicht gefunden: {path}"}],
                "is_error": True
            }
        
        if not dir_path.is_dir():
            return {
                "content": [{"type": "text", "text": f"❌ Kein Verzeichnis: {path}"}],
                "is_error": True
            }
        
        # Dateien auflisten
        items = list(dir_path.iterdir())
        
        if not items:
            return {
                "content": [{"type": "text", "text": f"📁 {dir_path} ist leer."}]
            }
        
        # Sortieren: Ordner zuerst, dann Dateien
        dirs = sorted([i for i in items if i.is_dir()], key=lambda x: x.name.lower())
        files = sorted([i for i in items if i.is_file()], key=lambda x: x.name.lower())
        
        lines = [f"📁 **Inhalt von {dir_path}:**", ""]
        
        for d in dirs:
            lines.append(f"  📂 {d.name}/")
        
        for f in files:
            size = f.stat().st_size
            size_str = _format_size(size)
            lines.append(f"  📄 {f.name} ({size_str})")
        
        lines.append(f"\n({len(dirs)} Ordner, {len(files)} Dateien)")
        
        return {
            "content": [{"type": "text", "text": "\n".join(lines)}]
        }
        
    except PermissionError:
        return {
            "content": [{"type": "text", "text": f"🔒 Keine Berechtigung für: {path}"}],
            "is_error": True
        }
    except Exception as e:
        return {
            "content": [{"type": "text", "text": f"❌ Fehler: {str(e)}"}],
            "is_error": True
        }


def _format_size(size: int) -> str:
    """Dateigröße formatieren."""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


# ============================================================================
# MCP SERVER ERSTELLEN
# ============================================================================

def create_tools_server():
    """
    Erstellt den MCP Server mit allen Tools.
    
    Diese Funktion wird von app.py importiert und aufgerufen.
    Der Server läuft In-Process - kein separater Prozess nötig!
    
    Returns:
        SDK MCP Server Instanz
    """
    return create_sdk_mcp_server(
        name="chatbot-tools",    # Server-Name (für Logging)
        version="1.0.0",         # Version
        tools=[                  # Liste aller Tools
            add_note,
            list_notes,
            search_notes,
            delete_note,
            get_current_time,
            list_directory,
        ]
    )


# Liste der Tool-Namen für allowed_tools
TOOL_NAMES = [
    "mcp__chatbot-tools__add_note",
    "mcp__chatbot-tools__list_notes",
    "mcp__chatbot-tools__search_notes",
    "mcp__chatbot-tools__delete_note",
    "mcp__chatbot-tools__get_current_time",
    "mcp__chatbot-tools__list_directory",
]


# ============================================================================
# DEMO / TEST
# ============================================================================

if __name__ == "__main__":
    """
    Direkter Test der Tools (ohne Flask/Chatbot).
    
    Zeigt wie man den MCP Server standalone nutzen kann.
    """
    import asyncio
    from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, AssistantMessage, TextBlock, ToolUseBlock
    
    async def test_tools():
        print("🧪 MCP Tools Test\n")
        
        # Server erstellen
        server = create_tools_server()
        
        # Optionen mit MCP Server
        options = ClaudeAgentOptions(
            mcp_servers={"tools": server},
            allowed_tools=TOOL_NAMES,
            system_prompt="Du bist ein hilfreicher Assistent mit Zugriff auf Notizen und Dateisystem.",
            max_turns=5,  # Mehr Turns für Tool-Chains
        )
        
        # Test-Prompts
        test_prompts = [
            "Wie spät ist es?",
            "Speichere eine Notiz: Milch kaufen",
            "Zeige mir alle meine Notizen",
            "Was ist im Home-Verzeichnis?",
        ]
        
        async with ClaudeSDKClient(options=options) as client:
            for prompt in test_prompts:
                print(f"\n👤 User: {prompt}")
                print("-" * 40)
                
                await client.query(prompt)
                
                async for message in client.receive_response():
                    if isinstance(message, AssistantMessage):
                        for block in message.content:
                            if isinstance(block, TextBlock):
                                print(f"🤖 Claude: {block.text}")
                            elif isinstance(block, ToolUseBlock):
                                print(f"🔧 Tool: {block.name}")
                                print(f"   Input: {block.input}")
    
    # Async Main ausführen
    asyncio.run(test_tools())
