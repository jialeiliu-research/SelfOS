# Physical Mac validation (earlier work)

This is an execution checklist and evidence template, not a completed compatibility report. Hosted macOS runners and Playwright WebKit do not establish native Safari, System Settings proxy or physical sleep/wake behavior. Record unavailable cases as not tested.

## Isolated setup

Use a separate macOS test user with no personal Claude Code, Codex or SelfOS history. The application authentication directory is per OS user, even when --root selects a different vault. Changing only --root does not isolate an existing user's password. Do not reset an established account for this test.

Use an independently installed wheel in a virtual environment and a fresh application root. From a directory outside the checkout, run the installed command with an explicit root and an unused port:

```sh
python -m selfos serve --root /absolute/path/to/isolated-selfos --port 7083
```

Confirm that Python imports selfos from the virtual environment, record the wheel SHA-256, and record the commit used to build it. These steps validate installed startup separately from running source files. Keep the chosen port local; do not stop unrelated services. All source files must contain invented conversations only. Use a local fixture provider with predetermined responses and request logs; no real provider key or paid model request is needed. If no fixture is available, mark model/import-dependent cases not tested.

## Machine and evidence record

Record date, macOS version/build, hardware model, CPU architecture, Python version, SelfOS commit/wheel hash, native Safari version, Chromium version, screen size and test-user isolation. Useful read-only commands are sw_vers, uname -m and python --version. Record Safari's version from About Safari. Redact usernames, paths, cookies, passwords, authorization headers and raw conversation content from shared logs.

For every case, save pass/fail/not tested, exact steps, expected/actual behavior and a sanitized screenshot or log. Include both Intel and Apple Silicon if available; passing one does not prove the other.

| Case | Expected behavior | Result / evidence |
|---|---|---|
| Installed startup | Starts from outside the checkout using the explicit root; auto-launch opens the local URL | Not tested |
| First password setup | Fresh test user completes browser setup without a CLI reset | Not tested |
| Login/logout | Protected page/API require login; logout revokes access, including browser back navigation | Not tested |
| Safari controls | Keyboard focus, dialogs, language and responsive controls work in native Safari | Not tested |
| Chromium controls | The same flow works in installed Chromium | Not tested |
| Overall navigation | Clicking Overall opens /life; back returns correctly without stale protected content | Not tested |
| Synthetic discovery | Default and custom Claude Code/Codex roots discover only invented test files | Not tested |
| Static system proxy | Automatic mode uses actual macOS HTTP/HTTPS proxy settings when environment proxies are absent | Not tested |
| Bypass rules | Matching bypass target reaches the fixture directly; nonmatching target uses the recording proxy | Not tested |
| Environment precedence | Explicit environment proxy takes precedence over system configuration | Not tested |
| Direct/manual modes | Direct bypasses configured proxy; manual uses the specified proxy | Not tested |
| Sleep/wake import | A short fixture import remains consistent after physical sleep and wake | Not tested |
| Network interruption | Failure is visible; retry preserves completed work and provenance | Not tested |
| Stop/restart/resume | Stop does not silently restart work; explicit resume avoids duplicate saved parts | Not tested |
| Backup/checkpoint consistency | Saved records, source links and checkpoint/backup counts remain consistent | Not tested |

## Proxy cases

Record the test network service and its initial proxy/bypass settings before changing them. Change only that test service, restore the original settings after testing, and record the restoration. Do not publish proxy credentials. PAC and SOCKS are outside the supported static HTTP/HTTPS behavior; report them as unsupported, not passing.

Use distinct recording proxy and fixture target endpoints. An automatic bypass for localhost can hide proxy behavior: record the target hostname/address and verify the route from logs, rather than interpreting a successful response as proof the proxy was used. If a controlled non-bypass target cannot be arranged, mark the system-proxy case not tested. Test HTTP and HTTPS separately; HTTPS requires a controlled TLS fixture and CONNECT-capable proxy without disabling certificate verification.

For environment precedence, start a separate app process with the explicit fixture proxy variables. For system-only testing, launch a process with proxy environment variables absent. Verify these independently from direct and manual modes. Capture only safe request method/target/status summaries; fixture credentials must be synthetic.

## Sleep and recovery sequence

1. Limit source selection to the invented fixture files and use a small bounded import. Record source selection, current saved-part count and expected fixture records.
2. Start the fixture import and wait until at least one checkpoint is saved. Record progress, then physically sleep the Mac. Wake it and inspect the current job state before clicking resume.
3. Interrupt the fixture network once, inspect the failure, then retry explicitly. Completed parts must remain saved and must not be duplicated.
4. Stop the operation, stop only this test application process, restart the same installed command/root and inspect progress. Confirm stopped work does not automatically restart. Resume explicitly.
5. Verify retained source links, record counts, backups and checkpoint identities in the isolated vault. Preserve mismatches and sanitized logs as defect evidence. Saving all parts is insufficient if provenance or recovery is wrong.

## Completion rule

Attach actual machine results to earlier work and update the compatibility report only for executed cases. Create focused fixes for reproducible failures. This checklist alone does not close earlier work; missing native-browser, proxy or sleep/wake evidence remains incomplete.
