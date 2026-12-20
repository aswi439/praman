"""Shared test fixtures: isolated data root, isolated database, one app per test."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

os.environ.setdefault("DYNAMISM_ASSISTANT_PROVIDER", "mock")


@pytest.fixture()
def data_dir(tmp_path: Path) -> Path:
    root = tmp_path / "data"
    root.mkdir(parents=True, exist_ok=True)
    return root


@pytest.fixture()
def settings(data_dir: Path):
    from dynamism.config import Settings

    return Settings(
        environment="test",
        data_dir=data_dir,
        database_url=f"sqlite:///{(data_dir / 'test.db').as_posix()}",
        log_level="WARNING",
        gateway_url="http://127.0.0.1:9",
        gateway_timeout_seconds=0.2,
        rate_limit_requests=1000,
    )


@pytest.fixture()
def app(settings):
    from dynamism.main import create_app

    return create_app(settings)


@pytest.fixture()
def client(app) -> Iterator[object]:
    from fastapi.testclient import TestClient

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def file_builders():
    """Small, real files for each supported parser. No sample data is shipped."""
    import io
    import struct
    import wave as wave_module
    import zipfile
    from types import SimpleNamespace

    def pdf(text: str = "Quarterly revenue grew twelve percent.") -> bytes:
        content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1", errors="replace")
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
            b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        ]
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for index, obj in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{index} 0 obj\n".encode() + obj + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objects) + 1}\n".encode()
        out += b"0000000000 65535 f \n"
        for offset in offsets:
            out += f"{offset:010d} 00000 n \n".encode()
        out += (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
        ).encode()
        return bytes(out)

    def scanned_pdf(text: str = "SCANNED PAGE 2026", *, page_size: tuple[int, int] = (600, 200)) -> bytes:
        """A PDF page with one JPEG image and no text layer, like a real scan."""
        from PIL import Image, ImageDraw

        width, height = page_size
        image = Image.new("RGB", (width, height), "white")
        draw = ImageDraw.Draw(image)
        draw.text((20, height // 3), text, fill="black", font_size=36)
        image_buffer = io.BytesIO()
        image.save(image_buffer, format="JPEG", quality=85)
        jpeg = image_buffer.getvalue()
        content = f"q {width} 0 0 {height} 0 0 cm /Im0 Do Q".encode()
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] "
                "/Resources << /XObject << /Im0 5 0 R >> >> /Contents 4 0 R >>"
            ).encode(),
            b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
            (
                f"<< /Type /XObject /Subtype /Image /Width {width} /Height {height} "
                "/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode "
                f"/Length {len(jpeg)} >>\nstream\n"
            ).encode()
            + jpeg
            + b"\nendstream",
        ]
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for index, obj in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{index} 0 obj\n".encode() + obj + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objects) + 1}\n".encode()
        out += b"0000000000 65535 f \n"
        for offset in offsets:
            out += f"{offset:010d} 00000 n \n".encode()
        out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        return bytes(out)

    def encrypted_pdf() -> bytes:
        from pypdf import PdfWriter

        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        writer.encrypt("secret")
        buffer = io.BytesIO()
        writer.write(buffer)
        return buffer.getvalue()

    def docx() -> bytes:
        from docx import Document

        document = Document()
        document.add_heading("Methodology", level=1)
        document.add_paragraph("Revenue grew twelve percent in the quarter.")
        table = document.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "Region"
        table.cell(0, 1).text = "Amount"
        table.cell(1, 0).text = "North"
        table.cell(1, 1).text = "120"
        document.core_properties.title = "Quarterly report"
        document.core_properties.author = "Finance"
        buffer = io.BytesIO()
        document.save(buffer)
        return buffer.getvalue()

    def xlsx() -> bytes:
        from openpyxl import Workbook

        book = Workbook()
        sheet = book.active
        sheet.title = "Revenue"
        sheet.append(["Region", "Amount", "Delta"])
        sheet.append(["North", 120, "=B2-B2"])
        sheet.append(["South", 80, 4])
        buffer = io.BytesIO()
        book.save(buffer)
        return buffer.getvalue()

    def pptx() -> bytes:
        from pptx import Presentation

        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[1])
        slide.shapes.title.text = "Findings"
        slide.placeholders[1].text = "Revenue grew twelve percent."
        slide.notes_slide.notes_text_frame.text = "Speaker note."
        buffer = io.BytesIO()
        presentation.save(buffer)
        return buffer.getvalue()

    def pptx_with_chart() -> bytes:
        from pptx import Presentation
        from pptx.chart.data import CategoryChartData
        from pptx.enum.chart import XL_CHART_TYPE
        from pptx.util import Inches

        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[5])
        slide.shapes.title.text = "Revenue by region"
        data = CategoryChartData()
        data.categories = ["North", "South", "West"]
        data.add_series("Revenue", (120, 80, 60))
        data.add_series("Target", (100, 100, 100))
        slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2), Inches(8), Inches(4), data)
        buffer = io.BytesIO()
        presentation.save(buffer)
        return buffer.getvalue()

    def png() -> bytes:
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (24, 18), (21, 94, 239)).save(buffer, format="PNG")
        return buffer.getvalue()

    def wav() -> bytes:
        buffer = io.BytesIO()
        with wave_module.open(buffer, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(8000)
            handle.writeframes(b"\x00\x00" * 8000)
        return buffer.getvalue()

    def mp4() -> bytes:
        def box(kind: bytes, payload: bytes) -> bytes:
            return struct.pack(">I", 8 + len(payload)) + kind + payload

        ftyp = box(b"ftyp", b"isom" + struct.pack(">I", 512) + b"isomiso2")
        mvhd_payload = (
            b"\x00\x00\x00\x00"
            + struct.pack(">I", 0)
            + struct.pack(">I", 0)
            + struct.pack(">I", 1000)
            + struct.pack(">I", 5000)
            + b"\x00" * 80
        )
        moov = box(b"moov", box(b"mvhd", mvhd_payload))
        return ftyp + moov

    def mp4_with_audio(wav_bytes: bytes, *, fps: int = 4) -> bytes:
        """A real MP4 with a video track and the given WAV as an AAC audio track."""
        import tempfile
        import wave as wave_module

        import av
        import numpy as np

        with wave_module.open(io.BytesIO(wav_bytes), "rb") as handle:
            rate = handle.getframerate()
            channels = handle.getnchannels()
            samples = np.frombuffer(handle.readframes(handle.getnframes()), dtype=np.int16)
        audio = samples.astype(np.float32).reshape(-1, channels)
        duration = len(audio) / rate
        out_path = Path(tempfile.gettempdir()) / "dynamism_fixture_video_speech.mp4"
        container = av.open(str(out_path), mode="w")
        try:
            video = container.add_stream("mpeg4", rate=fps)
            video.width, video.height, video.pix_fmt = 320, 240, "yuv420p"
            stream = container.add_stream("aac", rate=rate)
            stream.layout = "mono" if channels == 1 else "stereo"
            for _ in range(max(1, int(duration * fps))):
                picture = np.full((240, 320, 3), 255, dtype=np.uint8)
                picture[100:140, 20:300] = 0
                for packet in video.encode(av.VideoFrame.from_ndarray(picture, format="rgb24")):
                    container.mux(packet)
            for packet in video.encode():
                container.mux(packet)
            step = 1024
            for start in range(0, len(audio), step):
                chunk = audio[start:start + step]
                if len(chunk) == 0:
                    break
                flat = chunk.T.reshape(1, -1) if channels == 1 else chunk.T
                frame = av.AudioFrame.from_ndarray(flat, format="flt", layout=stream.layout)
                frame.sample_rate = rate
                for packet in stream.encode(frame):
                    container.mux(packet)
            for packet in stream.encode():
                container.mux(packet)
        finally:
            container.close()
        data = out_path.read_bytes()
        out_path.unlink(missing_ok=True)
        return data

    def zip_bytes(entries: dict[str, bytes]) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, data in entries.items():
                archive.writestr(name, data)
        return buffer.getvalue()

    return SimpleNamespace(
        pdf=pdf,
        scanned_pdf=scanned_pdf,
        encrypted_pdf=encrypted_pdf,
        docx=docx,
        xlsx=xlsx,
        pptx=pptx,
        pptx_with_chart=pptx_with_chart,
        png=png,
        wav=wav,
        mp4=mp4,
        mp4_with_audio=mp4_with_audio,
        zip=zip_bytes,
    )


@pytest.fixture()
def url_client(settings):
    from fastapi.testclient import TestClient

    from dynamism.main import create_app

    test_settings = settings.model_copy(update={"url_allow_private_addresses": True})
    app = create_app(test_settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def session(settings):
    from dynamism.db.session import init_engine, transaction

    init_engine(settings.effective_database_url)
    with transaction() as db:
        yield db
