# Official figures

F2 opens the active question's figure; F3 opens the most recent answered
question's figure. The keys work independently of pane placement.
The original installed image is retrieved from the question's historical pool
revision, verified by SHA-256, and extracted to a temporary directory.
Multiple figure references are opened separately.

The desktop must provide xdg-open and an associated image viewer.
Files remain available until the terminal examination exits.
The viewer is launched asynchronously; a successful launch does not guarantee
that the desktop application actually displayed the image. No network access
is required. Headless terminals and synthetic placeholder figures are not
supported by this viewer.

Manual acceptance: select an official figure-dependent question, open with F2,
answer it, then reopen with F3. Verify the printed figure label and readability.
