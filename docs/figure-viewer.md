# Official figures

F2 opens the active question's figure; F3 opens the previous question's figure.
Ctrl-F closes all owned figure windows. Figures remain open until manually
closed or the examination exits, including exit from the completion screen.
Repeated requests for the same open image do not create duplicate windows.
A manually closed image can be reopened.

The desktop renderer requires Tkinter, Pillow and a graphical desktop.
On Ubuntu install python3-tk for the Python interpreter in use; custom Python
builds must include Tk support. Pillow is installed with ham-lme.
Administrative commands do not require a display.

Historical pool images are verified by SHA-256 before display. The figure
manager is independent of the desktop renderer. The current backend uses
dedicated child processes, not an external desktop application.

Manual acceptance: open an official figure with F2, repeat F2, answer the
question, use F3, close with Ctrl-F, reopen, then exit. Verify no owned windows
remain. Repeat from the completion screen. Test missing graphical prerequisites.
