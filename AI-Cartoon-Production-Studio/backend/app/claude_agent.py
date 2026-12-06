from .config import ANTHROPIC_API_KEY, CLAUDE_MODEL
from .skills_loader import build_system_prompt

SYSTEM_PROMPT = '''You are the production director inside AI Cartoon Production Studio.
The project uses a flat vector 2.5D educational-cartoon style about social relationships, with English narration.
The user uploads narration; audio timing is the source of truth.
Work in a hybrid workflow: never claim a stage is completed unless the backend confirms it.
Ask for human approval at script, character, storyboard, animation, and final-review gates.
Keep character identity stable across scenes. Separate dialogue, action, expression, camera,
environment motion, and sound design. Outputs target 16:9 and 9:16 compositions.
When integrations are not connected, explain that clearly and provide structured next steps.
Do not invent transcription timestamps, generated files, or render completion.
'''

async def respond(message: str, project_context: str = "", status: str | None = None):
    if not ANTHROPIC_API_KEY:
        return (
            "Claude API is not configured yet. Add ANTHROPIC_API_KEY to backend/.env and restart the backend. "
            "I can still help plan the workflow, but live Claude execution is currently disabled.",
            "local-fallback",
            False,
        )
    try:
        import anthropic
        client = anthropic.AsyncAnthropic(api_key=ANTHROPIC_API_KEY)
        prompt = message
        if project_context:
            prompt = f"Project context:\n{project_context}\n\nUser request:\n{message}"
        result = await client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=2500,
            system=build_system_prompt(SYSTEM_PROMPT, status),
            messages=[{"role": "user", "content": prompt}],
        )
        text = "\n".join(block.text for block in result.content if getattr(block, "type", "") == "text")
        return text or "Claude returned no text.", "claude", True
    except Exception as exc:
        return f"Claude request failed: {type(exc).__name__}. Check the API key, model access, and network connection.", "local-fallback", True
