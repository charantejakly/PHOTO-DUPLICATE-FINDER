from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage, QPixmap
from core.image_loader import load_image_safe
import io

class ThumbnailWorker(QThread):
    thumbnail_ready = Signal(str, QPixmap)

    def __init__(self, filepath, size=(200, 200)):
        super().__init__()
        self.filepath = filepath
        self.size = size

    def run(self):
        try:
            img = load_image_safe(self.filepath, max_size=self.size)
            if img:
                # Convert PIL Image to QPixmap
                # Easiest way is to save to bytes, then load from bytes
                byte_io = io.BytesIO()
                img.save(byte_io, format='JPEG')
                
                qimg = QImage.fromData(byte_io.getvalue())
                if not qimg.isNull():
                    pixmap = QPixmap.fromImage(qimg)
                    self.thumbnail_ready.emit(self.filepath, pixmap)
        except Exception as e:
            print(f"Thumbnail error for {self.filepath}: {e}")
