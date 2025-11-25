import sys, json, subprocess, os, shutil, ctypes
from PyQt6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QHBoxLayout,
    QVBoxLayout, QGraphicsOpacityEffect, QFrame
)
from PyQt6.QtGui import (
    QPixmap, QFont, QKeyEvent, QIcon, QTransform, QFontMetrics,
    QPainter, QLinearGradient, QColor, QPainterPath
)
from PyQt6.QtCore import Qt, QPropertyAnimation, QEasingCurve, QParallelAnimationGroup, QPoint, QRectF
from PyQt6.QtWidgets import QGraphicsDropShadowEffect

# ------------------ Custom Gradient Label ------------------
class GradientLabel(QLabel):
    """Label that renders its text with a diagonal multi-stop gradient for higher visual fidelity."""
    def __init__(self, text: str, colors=None, parent=None):
        super().__init__(text, parent)
        self._gradient_colors = colors or ["#66d1ff", "#c392ff", "#ff6bd9"]
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        font = self.font()
        metrics = QFontMetrics(font)
        rect = self.rect()

        # Word-wrap manually to create QPainterPath lines
        words = self.text().split()
        lines = []
        current = ''
        for w in words:
            test = (current + ' ' + w).strip()
            if metrics.horizontalAdvance(test) <= rect.width() or not current:
                current = test
            else:
                lines.append(current)
                current = w
        if current:
            lines.append(current)

        total_height = len(lines) * metrics.height()
        start_y = (rect.height() - total_height) // 2 + metrics.ascent()

        path = QPainterPath()
        y = start_y
        for line in lines:
            line_width = metrics.horizontalAdvance(line)
            x = rect.left() + (rect.width() - line_width) / 2
            path.addText(x, y, font, line)
            y += metrics.height()

        # Diagonal gradient (top-left to bottom-right) using provided color stops
        gradient = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
        step = 1.0 / max(1, len(self._gradient_colors) - 1)
        for i, c in enumerate(self._gradient_colors):
            gradient.setColorAt(i * step, QColor(c))
        painter.fillPath(path, gradient)
        painter.end()

# ------------------ Design Constants ------------------
TITLE_FONT_FAMILY = "Press Start 2P"
SUB_FONT_FAMILY = "Press Start 2P"  # Consistent retro aesthetic
TITLE_VERTICAL_OFFSET = 100  # Minimum vertical space below expo bubble before titles
UNIFIED_TITLE_SIZE = 48
UNIFIED_AUTHOR_SIZE = 20

# Moderately light multi-stop gradient for title rendering
LIGHT_TEXT_GRADIENT_COLORS = ["#6FD9FF", "#5AB6FF", "#6F7BFF", "#A255FF", "#FF67DC"]
TITLE_GRADIENT_COLORS = LIGHT_TEXT_GRADIENT_COLORS

BASE_SIDE_MARGIN = 60
TITLE_AUTHOR_GAP = 8
TEXT_FRAME_PADDING = 18  # Unified padding for combined title/author frame
SINGLE_AUTHOR_THUMB_X_RATIO = 0.15
THUMB_SCALE_RATIO = 0.60
AUTHOR_SHADOW_BLUR = 40
AUTHOR_SHADOW_OFFSET_Y = 16
AUTHOR_SHADOW_ALPHA = 130
TITLE_BLOCK_RADIUS = 32
BLOCK_BG_COLOR = "rgba(0,0,0,0.28)"
BLOCK_BORDER_WIDTH = 3
BLOCK_BORDER_GRADIENT = "qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #75dbff, stop:0.5 #7b67ff, stop:1 #ff6fdf)"
SINGLE_AUTHOR_GAP_PIXELS = 50
MULTI_AUTHOR_THUMB_DOWN_SHIFT = 75
MULTI_AUTHOR_THUMB_BOTTOM_MARGIN = 20

class ImagesRegion(QWidget):
    def __init__(self, authors, thumb_path, single_author=False, parent=None):
        super().__init__(parent)
        self.authors = authors
        self.thumb_path = thumb_path
        self.single_author = single_author
        self.author_labels = []
        self.thumb_label = QLabel(self)
        self.thumb_label.setStyleSheet("background:transparent;")
        self.init_authors()

    def init_authors(self):
        for p in self.authors:
            lbl = QLabel(self)
            lbl.setStyleSheet("background:transparent;")
            self.author_labels.append(lbl)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.layout_images()

    def load_pixmap(self, path):
        pm = QPixmap(path)
        return pm if not pm.isNull() else QPixmap()

    def layout_images(self):
        if not self.author_labels:
            return
        h = self.height()
        w = self.width()
        count = len(self.author_labels)
        segment_width = w / max(1, count)

        # Compute thumbnail first to decide if we can avoid overlap
        thumb_pm = self.load_pixmap(self.thumb_path)
        thumb_scaled = None
        thumb_h = int(h * THUMB_SCALE_RATIO) if not thumb_pm.isNull() else 0
        if not thumb_pm.isNull():
            tmp = thumb_pm.scaled(thumb_h, thumb_h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            if not tmp.isNull():
                rounded = QPixmap(tmp.size())
                rounded.fill(Qt.GlobalColor.transparent)
                painter = QPainter(rounded)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                path = QPainterPath(); path.addRoundedRect(QRectF(0, 0, tmp.width(), tmp.height()), 28, 28)
                painter.setClipPath(path)
                painter.drawPixmap(0, 0, tmp)
                painter.end()
                thumb_scaled = rounded
            else:
                thumb_scaled = tmp

        # Desired non-overlap strategy: reserve vertical space for thumbnail if authors can still be reasonably tall.
        # Define minimal acceptable author height ratio; if remaining space below thumbnail is too small, fall back to overlap.
        GAP_BELOW_THUMB = 20
        MIN_AUTHOR_HEIGHT_RATIO = 0.55  # authors shouldn't shrink below 55% of region height unless forced
        thumb_center_y = h / 2
        non_overlap_start_y = int(thumb_center_y + (thumb_h / 2) + GAP_BELOW_THUMB) if thumb_scaled else 0
        available_height_non_overlap = h - non_overlap_start_y
        use_non_overlap = thumb_scaled is not None and available_height_non_overlap >= int(h * MIN_AUTHOR_HEIGHT_RATIO)

        target_h = available_height_non_overlap if use_non_overlap else h
        author_y = non_overlap_start_y if use_non_overlap else 0

        # Position author images (possibly shifted down to avoid thumbnail)
        for idx, lbl in enumerate(self.author_labels):
            pm = self.load_pixmap(self.authors[idx])
            if pm.isNull():
                lbl.hide(); continue
            scaled = pm.scaled(int(target_h * pm.width() / pm.height()), target_h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            if scaled.width() > segment_width * 0.9:
                scaled = scaled.scaled(int(segment_width * 0.9), target_h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            lbl.setPixmap(scaled)
            lbl.setFixedSize(scaled.size())
            if self.single_author and thumb_scaled is not None:
                # Reserve space on left for thumbnail plus gap; center author in remaining space
                reserved_left = thumb_scaled.width() + SINGLE_AUTHOR_GAP_PIXELS + int(w * SINGLE_AUTHOR_THUMB_X_RATIO)
                remaining_width = max(1, w - reserved_left)
                x = int(reserved_left + (remaining_width - scaled.width()) / 2)
            else:
                center_x = segment_width * idx + segment_width / 2
                x = int(center_x - scaled.width() / 2)
            lbl.move(x, author_y)
            shadow = QGraphicsDropShadowEffect(); shadow.setBlurRadius(AUTHOR_SHADOW_BLUR); shadow.setOffset(0, AUTHOR_SHADOW_OFFSET_Y); shadow.setColor(QColor(0,0,0, AUTHOR_SHADOW_ALPHA)); lbl.setGraphicsEffect(shadow)
            lbl.show()

        # Place thumbnail (always mid-region vertically); may overlap if authors needed full height
        if thumb_scaled is None:
            self.thumb_label.hide()
        else:
            self.thumb_label.setPixmap(thumb_scaled)
            self.thumb_label.setFixedSize(thumb_scaled.size())
            shadow = QGraphicsDropShadowEffect(); shadow.setBlurRadius(36); shadow.setOffset(0,12); shadow.setColor(QColor(0,0,0,140)); self.thumb_label.setGraphicsEffect(shadow)
            # Base centered y
            y = int(h / 2 - thumb_scaled.height() / 2)
            # For 3 or 4 authors, shift downward to reveal more of centered faces
            if not self.single_author and count >= 3:
                y = min(h - thumb_scaled.height() - MULTI_AUTHOR_THUMB_BOTTOM_MARGIN, y + MULTI_AUTHOR_THUMB_DOWN_SHIFT)
            if self.single_author:
                x = int(w * SINGLE_AUTHOR_THUMB_X_RATIO)
            else:
                x = int(w / 2 - thumb_scaled.width() / 2)
            self.thumb_label.move(x, y)
            self.thumb_label.show(); self.thumb_label.raise_()

class ArcadeLauncher(QWidget):
    def __init__(self):
        super().__init__()
        with open("config.json", "r") as f:
            cfg = json.load(f)
            self.programs = cfg["programs"]
            # Optional controller profile settings
            self.launcher_profile = cfg.get("launcher_controller_profile")
            self.antimicrox_exe = cfg.get("antimicrox_exe", "antimicrox")  # fallback assumes in PATH

        # Track running controller mapper process
        self.controller_process = None

        self.index = 0
        self.is_animating = False  # Prevent rapid clicking during animation
        self.init_ui()
        self.showFullScreen()
        # Apply launcher profile after UI shows
        self.apply_controller_profile(self.launcher_profile)

    def init_ui(self):
        self.setWindowTitle("iCan Winter Expo 2026")
        
        # Set the main window background - this stays static
        # Vibrant multi-stop gradient (blue -> purple -> pink) + subtle radial glow
        self.setStyleSheet("""
            QWidget {
                /* Aggressive diagonal multi-stop gradient */
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0.00 #11DBFF,
                    stop:0.12 #05C4FF,
                    stop:0.30 #2359FF,
                    stop:0.48 #4E00D5,
                    stop:0.65 #7A00FF,
                    stop:0.82 #B600FF,
                    stop:1.00 #FF3DFE);
                color: white;
                font-family: 'Press Start 2P', 'Courier New', monospace;
            }
            QLabel {
                color: white;
                background: transparent;
            }
            QPushButton {
                border: none;
                background: rgba(0,0,0,0.28);
                padding: 10px;
                border-radius: 50px;
            }
            QPushButton:hover { background: rgba(255, 255, 255, 0.18); }
            QPushButton:pressed { background: rgba(255, 255, 255, 0.30); }
        """)

        # Main layout - completely transparent
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(main_layout)

        # Create static expo bubble - positioned absolutely (enhanced styling)
        self.expo_bubble = QLabel("iCan Winter Expo 2026", self)
        self.expo_bubble.setFont(QFont(TITLE_FONT_FAMILY, 14, QFont.Weight.Bold))
        self.expo_bubble.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.expo_bubble.setStyleSheet("""
            background-color: rgba(255,255,255,0.90);
            border-radius: 26px;
            padding: 14px 32px 12px 32px;
            color: #111;
            letter-spacing: 1px;
            font-weight: 800;
            border: 3px solid qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 #5ecbff, stop:0.5 #a775ff, stop:1 #ff5ebf);
        """)
        self.expo_bubble.adjustSize()
        self.expo_bubble.move(50, 50)
        # Shadow effect for expo bubble (replaces unsupported CSS box-shadow)
        bubble_shadow = QGraphicsDropShadowEffect(); bubble_shadow.setBlurRadius(24); bubble_shadow.setOffset(0,8); bubble_shadow.setColor(QColor(0,0,0,90)); self.expo_bubble.setGraphicsEffect(bubble_shadow)
        # Optional noise overlay for subtle texture
        noise_path = os.path.join("assets", "noise.png")
        if os.path.exists(noise_path):
            self.noise_overlay = QLabel(self)
            self.noise_overlay.setStyleSheet(f"background-image: url('{noise_path}'); background-repeat: repeat; opacity: 0.07;")
            self.noise_overlay.lower()
            geo = QApplication.primaryScreen().geometry()
            self.noise_overlay.setGeometry(0, 0, geo.width(), geo.height())
            # Ensure overlay doesn't block input or steal focus
            self.noise_overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            self.noise_overlay.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        else:
            self.noise_overlay = None

        # Dark vignette overlay (radial gradient) - sits above background, below UI elements
        self.vignette = QLabel(self)
        geo = QApplication.primaryScreen().geometry()
        self.vignette.setGeometry(0, 0, geo.width(), geo.height())
        self.vignette.setStyleSheet("""
            background: qradialgradient(cx:0.5, cy:0.5, radius:1.0,
                stop:0.0 rgba(0,0,0,0),
                stop:0.55 rgba(0,0,0,0),
                stop:0.72 rgba(0,0,0,70),
                stop:0.85 rgba(0,0,0,120),
                stop:1.0 rgba(0,0,0,170));
        """)
        self.vignette.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.vignette.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.vignette.lower()  # keep it just above the window background
        if getattr(self, 'noise_overlay', None):
            self.noise_overlay.lower()  # ensure noise stays below vignette for subtle mix

        # Ensure main window can receive key events (Escape, arrows, etc.)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFocus()
        
        # Create static navigation arrows - positioned absolutely
        self.prev_btn = QPushButton(self)
        self.prev_btn.clicked.connect(self.prev_game_with_animation)
        
        # Load and set the arrow image for previous button (flipped) - NOW BIGGER, ICON ONLY
        arrow_pixmap = QPixmap("assets/arrow.png")
        if not arrow_pixmap.isNull():
            flipped_pixmap = arrow_pixmap.scaled(130, 130, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)  # Increased size
            transform = QTransform()
            transform.scale(-1, 1)
            flipped_pixmap = flipped_pixmap.transformed(transform, Qt.TransformationMode.SmoothTransformation)
            self.prev_btn.setIcon(QIcon(flipped_pixmap))
            self.prev_btn.setIconSize(flipped_pixmap.size())
        
        self.prev_btn.setFixedSize(flipped_pixmap.size())
        self.prev_btn.setStyleSheet("QPushButton { background: transparent; border:none; padding:0px;} QPushButton:hover { background: transparent;} QPushButton:pressed { background: transparent; }")
        # Subtle drop shadow directly under icon
        prev_shadow = QGraphicsDropShadowEffect(); prev_shadow.setBlurRadius(35); prev_shadow.setOffset(0,10); prev_shadow.setColor(QColor(0,0,0,160)); self.prev_btn.setGraphicsEffect(prev_shadow)

        self.next_btn = QPushButton(self)
        self.next_btn.clicked.connect(self.next_game_with_animation)
        
        if not arrow_pixmap.isNull():
            scaled_pixmap = arrow_pixmap.scaled(130, 130, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.next_btn.setIcon(QIcon(scaled_pixmap))
            self.next_btn.setIconSize(scaled_pixmap.size())
        self.next_btn.setFixedSize(scaled_pixmap.size())
        self.next_btn.setStyleSheet("QPushButton { background: transparent; border:none; padding:0px;} QPushButton:hover { background: transparent;} QPushButton:pressed { background: transparent; }")
        next_shadow = QGraphicsDropShadowEffect(); next_shadow.setBlurRadius(35); next_shadow.setOffset(0,10); next_shadow.setColor(QColor(0,0,0,160)); self.next_btn.setGraphicsEffect(next_shadow)

        # Dynamic content area - physically constrained to safe zone
        screen_geometry = QApplication.primaryScreen().geometry()
        margin = 150  # Reduced to allow larger author images without clipping
        safe_width = screen_geometry.width() - (2 * margin)  # Width that cannot reach arrows
        
        self.content_widget = QWidget()
        self.content_widget.setFixedSize(safe_width, screen_geometry.height())
        self.content_widget.setStyleSheet("background: transparent;")  # Transparent!
        
        # Create a container to center the smaller content widget
        content_container = QWidget()
        content_container.setFixedSize(screen_geometry.width(), screen_geometry.height())
        content_container.setStyleSheet("background: transparent;")
        
        container_layout = QHBoxLayout(content_container)
        container_layout.setContentsMargins(margin, 0, margin, 0)  # Center with margins
        container_layout.addWidget(self.content_widget)
        
        self.content_layout = QHBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(0, 0, 0, 0)

        # Add content container to main layout
        main_layout.addWidget(content_container)

        # Position arrows after getting screen size
        self.position_static_elements()
        
        # Make sure arrows and expo bubble stay on top
        self.expo_bubble.raise_()
        self.prev_btn.raise_()
        self.next_btn.raise_()

        # Load and display first game
        self.update_game()

    # ------------------ Dynamic Spacing ------------------
    def dynamic_top_offset(self) -> int:
        """Compute a safe top offset so the title never overlaps the expo bubble."""
        if hasattr(self, 'expo_bubble'):
            bubble_bottom = self.expo_bubble.y() + self.expo_bubble.height()
            # Add padding below bubble; ensure at least original TITLE_VERTICAL_OFFSET
            return max(TITLE_VERTICAL_OFFSET, bubble_bottom + 30)
        return TITLE_VERTICAL_OFFSET

    def position_static_elements(self):
        """Position static elements based on screen size"""
        screen_geometry = QApplication.primaryScreen().geometry()
        
        # Position arrows (dynamic based on icon height)
        self.prev_btn.move(50, screen_geometry.height() // 2 - self.prev_btn.height() // 2)
        self.next_btn.move(screen_geometry.width() - (50 + self.next_btn.width()), screen_geometry.height() // 2 - self.next_btn.height() // 2)

    def resizeEvent(self, event):
        """Handle window resize to keep static elements positioned correctly"""
        super().resizeEvent(event)
        if hasattr(self, 'expo_bubble'):
            # Keep expo bubble in top-left
            self.expo_bubble.move(50, 50)
        if hasattr(self, 'prev_btn') and hasattr(self, 'next_btn'):
            # Keep arrows centered vertically (dynamic)
            self.prev_btn.move(50, self.height() // 2 - self.prev_btn.height() // 2)
            self.next_btn.move(self.width() - (50 + self.next_btn.width()), self.height() // 2 - self.next_btn.height() // 2)
        if hasattr(self, 'vignette'):
            self.vignette.setGeometry(0, 0, self.width(), self.height())

    def prev_game_with_animation(self):
        """Previous game with button press animation"""
        self.animate_button_press(self.prev_btn)
        self.prev_game()

    def next_game_with_animation(self):
        """Next game with button press animation"""
        self.animate_button_press(self.next_btn)
        self.next_game()

    def animate_button_press(self, button):
        """Animate button press with scale effect"""
        if hasattr(self, 'button_animations') and button in self.button_animations:
            return  # Already animating
        
        if not hasattr(self, 'button_animations'):
            self.button_animations = {}
        
        # Scale down animation
        scale_down = QPropertyAnimation(button, b"geometry")
        scale_down.setDuration(100)
        scale_down.setEasingCurve(QEasingCurve.Type.OutCubic)
        
        original_rect = button.geometry()
        pressed_rect = original_rect.adjusted(8, 8, -8, -8)  # Shrink by 8px on each side
        
        scale_down.setStartValue(original_rect)
        scale_down.setEndValue(pressed_rect)
        
        # Scale back up animation
        scale_up = QPropertyAnimation(button, b"geometry")
        scale_up.setDuration(150)
        scale_up.setEasingCurve(QEasingCurve.Type.OutBounce)
        scale_up.setStartValue(pressed_rect)
        scale_up.setEndValue(original_rect)
        
        # Chain animations
        scale_down.finished.connect(scale_up.start)
        scale_up.finished.connect(lambda: self.button_animations.pop(button, None))
        
        self.button_animations[button] = (scale_down, scale_up)
        scale_down.start()

    # ------------------ Layout & Content Building ------------------
    def update_game(self):
        # For initial load without animation - use constrained content widget size
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self.clear_layout(item.layout())

        # Create initial game widget using the actual content widget dimensions
        content_width = self.content_widget.width()  # Use constrained width
        content_height = self.content_widget.height()
        
        game_widget = QWidget()
        game_widget.setFixedSize(content_width, content_height)
        game_layout = QHBoxLayout(game_widget)
        game_layout.setContentsMargins(0, 0, 0, 0)
        
        self.build_game_layout(game_layout, self.programs[self.index])
        
        game_widget.setParent(self.content_widget)
        game_widget.move(0, 0)
        # Fade-in effect for first load
        opacity_effect = QGraphicsOpacityEffect()
        game_widget.setGraphicsEffect(opacity_effect)
        fade_anim = QPropertyAnimation(opacity_effect, b"opacity")
        fade_anim.setDuration(450)
        fade_anim.setStartValue(0.0)
        fade_anim.setEndValue(1.0)
        game_widget.show()
        fade_anim.start()
        self.initial_fade_anim = fade_anim  # Keep reference to prevent GC
        self.current_game_widget = game_widget

    def build_game_layout(self, layout, game):
        container = QWidget()
        container.setStyleSheet("background: transparent;")
        v = QVBoxLayout(container)
        v.setContentsMargins(BASE_SIDE_MARGIN, 0, BASE_SIDE_MARGIN, 0)
        v.setSpacing(0)
        content_width = self.content_widget.width() - 2 * BASE_SIDE_MARGIN
        # Combined bordered frame with title (gradient) and author inside
        combined_padding = TEXT_FRAME_PADDING
        text_frame = QWidget(); text_frame.setFixedWidth(content_width)
        text_frame.setStyleSheet(f"background:{BLOCK_BG_COLOR}; border-radius:{TITLE_BLOCK_RADIUS}px; border:{BLOCK_BORDER_WIDTH}px solid {BLOCK_BORDER_GRADIENT};")
        text_layout = QVBoxLayout(text_frame)
        text_layout.setContentsMargins(combined_padding, combined_padding, combined_padding, combined_padding)
        text_layout.setSpacing(TITLE_AUTHOR_GAP)

        title = GradientLabel(game["title"], TITLE_GRADIENT_COLORS)
        title.setFont(QFont(TITLE_FONT_FAMILY, UNIFIED_TITLE_SIZE, QFont.Weight.Bold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setWordWrap(True)
        title.setFixedWidth(content_width - 2 * combined_padding)
        text_layout.addWidget(title)

        author_text = "by " + (" & ".join(game["authors"]) if len(game["authors"])==2 else ", ".join(game["authors"]))
        author_inner = QLabel(author_text)
        author_inner.setFont(QFont(SUB_FONT_FAMILY, UNIFIED_AUTHOR_SIZE, QFont.Weight.Bold))
        author_inner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        author_inner.setWordWrap(True)
        author_inner.setFixedWidth(content_width - 2 * combined_padding)
        # Ensure no inner border/frame appears
        author_inner.setFrameShape(QFrame.Shape.NoFrame)
        author_inner.setStyleSheet("background: transparent; border: none; padding: 0px;")
        text_layout.addWidget(author_inner)

        v.addSpacing(self.dynamic_top_offset())
        v.addWidget(text_frame)
        # Images region fills remainder
        v.addSpacing(4)
        images_region = ImagesRegion(game["author_images"], game["thumbnail"], single_author=len(game["author_images"])==1)
        images_region.setStyleSheet("background:transparent;")
        v.addWidget(images_region, 1)
        layout.addWidget(container)

    def clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self.clear_layout(item.layout())

    # Removed unused font sizing and rounded_pixmap helpers (legacy from pre-refactor)

    # Removed old per-layout builder methods in favor of unified build_game_layout

    # ------------------ Navigation ------------------
    def prev_game(self):
        if self.is_animating:
            return
        new_index = (self.index - 1) % len(self.programs)
        self.slide_to_game(new_index, direction="right")

    def next_game(self):
        if self.is_animating:
            return
        new_index = (self.index + 1) % len(self.programs)
        self.slide_to_game(new_index, direction="left")

    # ------------------ Slide Transition Logic ------------------
    def slide_to_game(self, new_index, direction="left"):
        if self.is_animating:
            return
            
        self.is_animating = True
        old_index = self.index
        self.index = new_index
        
        # Get the actual content widget dimensions (already constrained)
        content_width = self.content_widget.width()  # This is the safe width
        content_height = self.content_widget.height()
        
        # Create container for sliding animation - double the safe width
        animation_container = QWidget()
        animation_container.setFixedSize(content_width * 2, content_height)
        animation_container.setParent(self.content_widget)
        animation_container.move(0, 0)  # Start at content widget origin
        animation_container.show()
        
        # Create layout for animation container
        anim_layout = QHBoxLayout(animation_container)
        anim_layout.setContentsMargins(0, 0, 0, 0)
        anim_layout.setSpacing(0)
        
        # Create old and new content widgets - safe width
        old_content = QWidget()
        old_content.setFixedSize(content_width, content_height)
        old_layout = QHBoxLayout(old_content)
        old_layout.setContentsMargins(0, 0, 0, 0)
        self.build_game_layout(old_layout, self.programs[old_index])
        
        new_content = QWidget()
        new_content.setFixedSize(content_width, content_height)
        new_layout = QHBoxLayout(new_content)
        new_layout.setContentsMargins(0, 0, 0, 0)
        self.build_game_layout(new_layout, self.programs[new_index])
        
        # Add content widgets to animation layout
        if direction == "left":
            anim_layout.addWidget(old_content)
            anim_layout.addWidget(new_content)
            start_x = 0  # Start at content widget origin
            end_x = -content_width  # Slide left by content width
        else:  # direction == "right"
            anim_layout.addWidget(new_content)
            anim_layout.addWidget(old_content)
            start_x = -content_width  # Start left of content widget
            end_x = 0  # End at content widget origin
        
        # Position animation container
        animation_container.move(start_x, 0)
        
        # Position animation
        pos_anim = QPropertyAnimation(animation_container, b"pos")
        pos_anim.setDuration(520)
        pos_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        pos_anim.setStartValue(animation_container.pos())
        pos_anim.setEndValue(QPoint(end_x, 0))

        # Opacity fade for new content
        new_opacity = QGraphicsOpacityEffect(new_content)
        new_content.setGraphicsEffect(new_opacity)
        fade_anim = QPropertyAnimation(new_opacity, b"opacity")
        fade_anim.setDuration(520)
        fade_anim.setStartValue(0.0)
        fade_anim.setEndValue(1.0)

        # Group animations
        group = QParallelAnimationGroup()
        group.addAnimation(pos_anim)
        group.addAnimation(fade_anim)
        group.finished.connect(lambda: self.slide_animation_finished(animation_container, new_content))

        if hasattr(self, 'current_game_widget') and self.current_game_widget:
            self.current_game_widget.hide()
        group.start()
        # Keep reference so animations aren't garbage collected prematurely
        self.current_animation_group = group

    def slide_animation_finished(self, animation_container, new_content):
        # Clean up old content
        if hasattr(self, 'current_game_widget') and self.current_game_widget:
            self.current_game_widget.deleteLater()
        
        # Clean up animation container
        animation_container.deleteLater()
        
        # Create final content widget - use constrained dimensions
        content_width = self.content_widget.width()  # Use constrained width
        content_height = self.content_widget.height()
        
        final_content = QWidget()
        final_content.setFixedSize(content_width, content_height)
        final_layout = QHBoxLayout(final_content)
        final_layout.setContentsMargins(0, 0, 0, 0)
        self.build_game_layout(final_layout, self.programs[self.index])
        
        final_content.setParent(self.content_widget)
        final_content.move(0, 0)
        final_content.show()
        
        self.current_game_widget = final_content
        self.is_animating = False

    def launch_game(self):
        game = self.programs[self.index]
        # Switch to game-specific controller profile if specified
        profile_path = game.get("controller_profile")
        if profile_path:
            self.apply_controller_profile(profile_path)
        self.hide()
        subprocess.run(game["exe_path"])
        self.showFullScreen()
        # Restore launcher profile after returning
        self.apply_controller_profile(self.launcher_profile)

    def keyPressEvent(self, event: QKeyEvent):
        if self.is_animating:
            return  # Ignore input during animation
            
        key = event.text()
        if key == "[":
            self.prev_game_with_animation()
        elif key == "]":
            self.next_game_with_animation()
        elif event.key() == Qt.Key.Key_Return or event.key() == Qt.Key.Key_Enter or event.key() == Qt.Key.Key_Space:
            self.launch_game()
        elif event.key() == Qt.Key.Key_Escape:
            QApplication.quit()
        elif event.key() == Qt.Key.Key_Left:
            self.prev_game_with_animation()
        elif event.key() == Qt.Key.Key_Right:
            self.next_game_with_animation()

    # ---------------- Controller Profile Management -----------------
    def apply_controller_profile(self, profile_path: str | None):
        """Load a controller mapping profile via AntiMicroX. If executable or profile is missing, silently skip.
        Behavior: terminate previously started AntiMicroX instance (only the one we launched) before starting new one.
        After launch: attempt to minimize AntiMicroX window and restore focus to launcher.
        """
        if not profile_path:
            print("[Controller] No profile specified; skipping.")
            return
        if not os.path.exists(profile_path):
            print(f"[Controller] Profile not found: {profile_path}")
            return
        # Normalize executable path (strip accidental quotes)
        exe = self.antimicrox_exe.strip().strip('"')
        exe_is_path = os.path.isabs(exe) or exe.lower().endswith('.exe')
        resolved_exe = None
        if exe_is_path:
            if os.path.isfile(exe):
                resolved_exe = exe
            else:
                print(f"[Controller] AntiMicroX path not found: {exe}")
                return
        else:
            # Search in PATH
            found = shutil.which(exe)
            if found:
                resolved_exe = found
            else:
                print(f"[Controller] AntiMicroX executable not found in PATH: {exe}")
                return
        # Basic execute permission check
        if not os.access(resolved_exe, os.X_OK):
            print(f"[Controller] AntiMicroX not executable (permission issue?): {resolved_exe}")
            return
        # Terminate prior process we own
        if self.controller_process and self.controller_process.poll() is None:
            try:
                self.controller_process.terminate()
                print("[Controller] Previous AntiMicroX instance terminated.")
            except Exception as e:
                print(f"[Controller] Failed to terminate previous instance: {e}")
        try:
            args = [resolved_exe, "--profile", profile_path]
            self.controller_process = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(f"[Controller] Applied profile: {profile_path}")
            # Schedule window minimize & refocus (AntiMicroX may take a moment to create its window)
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(300, self._minimize_antimicrox_and_refocus)
            QTimer.singleShot(900, self._minimize_antimicrox_and_refocus)  # second attempt fallback
        except Exception as e:
            print(f"[Controller] Failed to start AntiMicroX ({resolved_exe}) with profile {profile_path}: {e}")
            self.controller_process = None

    def _minimize_antimicrox_and_refocus(self):
        """Attempt to find AntiMicroX window by process id, minimize it, then refocus this launcher."""
        if not self.controller_process or self.controller_process.poll() is not None:
            return
        pid = self.controller_process.pid
        user32 = ctypes.windll.user32
        EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_int, ctypes.c_int)

        SW_MINIMIZE = 6
        minimized_any = False

        def callback(hwnd, lParam):
            nonlocal minimized_any
            proc_id = ctypes.c_ulong()
            ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(proc_id))
            if proc_id.value == pid:
                # Minimize and indicate success
                user32.ShowWindow(hwnd, SW_MINIMIZE)
                minimized_any = True
            return True

        try:
            user32.EnumWindows(EnumWindowsProc(callback), 0)
            if minimized_any:
                print("[Controller] AntiMicroX window minimized; refocusing launcher.")
        except Exception:
            pass
        # Refocus launcher
        self.activateWindow()
        self.raise_()
        self.setFocus()

    def closeEvent(self, event):
        # Cleanup controller process on exit
        if self.controller_process and self.controller_process.poll() is None:
            try:
                self.controller_process.terminate()
            except Exception:
                pass
        super().closeEvent(event)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = ArcadeLauncher()
    w.show()
    sys.exit(app.exec())
