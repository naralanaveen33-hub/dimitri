# Dimitri — AI-Assisted Code Patch Generation & Validation

> **Phase 6 Status:** AI-Assisted Code Patch Generation (Completed)  
> **Mandatory Safety Rule:** All candidate patches are generated, validated, and committed strictly within isolated Git repair workspaces on ephemeral branches (`fix/incident-INC-YYYY-NNNNNN`). The `main` production branch and live files are NEVER checked out, modified, or deployed.

---

## 1. Overview & Architecture

Phase 6 implements the transition from **Diagnosing Code Deficiencies (Phase 5)** to **Formulating Validated, Sandboxed Code Patches (Phase 6)**.

```
┌─────────────────────────────────────────────────────────────┐
│          Phase 5 Code Diagnosis (WAITING_FOR_REPAIR)        │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│                 AI Provider Abstraction Layer               │
│  - Formulates minimal, targeted Python replacement          │
│  - Generates unified diff and metadata                      │
│  - Supports MockAIProvider (Deterministic test suite)       │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│                  Multi-Stage Patch Validator                │
│  1. Path Whitelist (app/ only; blocks .env, agent/, etc.)   │
│  2. Secret Scanning (Rejects AWS keys, private keys, tokens)│
│  3. Python AST Check (Verifies ast.parse syntax validity)   │
│  4. Dangerous Token Filter (Blocks eval, exec, os.system)   │
│  5. Scope & Size Limits (Lines <= 300, Bytes <= 100KB)      │
│  6. Confidence Assessment (Confidence >= 0.70)              │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│               Git Ephemeral Workspace Manager               │
│  - Creates branch: fix/incident-INC-YYYY-NNNNNN             │
│  - Spawns isolated worktree / sandbox directory             │
│  - Writes and commits patch ONLY on repair branch           │
│  - Base 'main' branch remains completely untouched          │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│                 Incident State Machine Update               │
│  - Transition: PATCH_PROPOSED (with patch diff & commit)    │
│  - Ready for future isolated sandbox testing & verification │
└─────────────────────────────────────────────────────────────┘
```

---

## 2. Core Subsystems

### A. AI Provider Abstraction (`agent/patching/ai_provider.py`)
- `AIProviderProtocol`: Base interface defining `generate_patch()`.
- `PatchPromptBuilder`: Packages diagnostic findings into clean, instruction-tuned prompts while stripping sensitive environment variables or secrets.
- `MockAIProvider`: Pre-programmed deterministic provider supporting 8 scenario modes:
  - `valid_patch`: Produces defensive fallback logic.
  - `malformed_response`: Emits Python syntax errors for testing AST rejection.
  - `forbidden_file`: Attempts to modify `.env` or system files.
  - `path_traversal`: Attempts `../../etc/shadow` directory traversal.
  - `secret_injection`: Injects hardcoded API credentials.
  - `malicious_command_output`: Injects `os.system("rm -rf ...")`.
  - `oversized_patch`: Injects excessive lines to test size limits.
  - `low_confidence_response`: Emits sub-threshold confidence scores.

### B. Patch Validator (`agent/patching/patch_validator.py`)
- Executes 6 rigorous verification gates before permitting any file write.
- Rejects any patch violating boundaries, containing syntax errors, or harboring security risks.

### C. Git Workspace Manager (`agent/patching/git_manager.py`)
- Spawns ephemeral worktrees or sandboxes attached to isolated repair branches (`fix/incident-...`).
- Applies and commits validated changes strictly within the isolated workspace.
- Cleans up ephemeral worktrees without deleting the Git commit history on the repair branch.

---

## 3. Incident Lifecycle Integration

For code repair, the lifecycle expands as follows:

```
DETECTED
   ↓
DIAGNOSING
   ↓
EVIDENCE_COLLECTED
   ↓
DIAGNOSIS_COMPLETE
   ↓
REPAIR_PROPOSED
   ↓
WAITING_FOR_REPAIR
   ↓
PATCH_GENERATING
   ↓
PATCH_VALIDATING
   ↓
PATCH_PROPOSED (Isolated repair branch created & committed)
   ↓ (or PATCH_REJECTED if validation gates fail)
```

---

## 4. Strict Safety Guardrails in Phase 6

- ❌ **No modification of production source files.**
- ❌ **No checkout or modification of the `main` branch.**
- ❌ **No automated merging.**
- ❌ **No remote Git pushes.**
- ❌ **No Docker socket mounted in agent container.**
- ❌ **No execution of AI-generated shell commands or unvalidated code.**
- ❌ **No automated deployment or container restarts for code patches.**
