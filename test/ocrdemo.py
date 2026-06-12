import os
import io
import time
import base64
from datetime import datetime

import fitz
from PIL import Image
from openai import OpenAI


# ================= 配置 =================

API_KEY = os.getenv("KEY")

MODEL_NAME = "deepseek-ai/DeepSeek-OCR"

PDF_PATH = "text01_副本.pdf"

PROMPT = """
请完整识别图片中的所有内容。

要求：
1. 保留标题
2. 保留页码
3. 保留章节
4. 保留表格
5. 保留条款编号
6. 仅输出识别结果
"""

DPI = 200

MAX_TOKENS = 8190

RETRY_TIMES = 3


# =======================================


class SiliconFlowOCR:

    def __init__(self, api_key, model_name):
        self.client = OpenAI(
            api_key=api_key,
            base_url="https://api.siliconflow.cn/v1"
        )

        self.model_name = model_name

    def render_page(self, page, dpi=200):

        zoom = dpi / 72

        matrix = fitz.Matrix(zoom, zoom)

        pix = page.get_pixmap(
            matrix=matrix,
            alpha=False
        )

        img_bytes = pix.tobytes("png")

        return Image.open(io.BytesIO(img_bytes))

    def image_to_base64(self, image):

        if image.mode != "RGB":
            image = image.convert("RGB")

        buffer = io.BytesIO()

        # OCR推荐PNG
        image.save(
            buffer,
            format="PNG"
        )

        return base64.b64encode(
            buffer.getvalue()
        ).decode("utf-8")

    def recognize_image(self, image):

        image_base64 = self.image_to_base64(image)

        last_error = None

        for retry in range(RETRY_TIMES):

            try:

                response = self.client.chat.completions.create(
                    model=self.model_name,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "image_url",
                                    "image_url": {
                                        "url": (
                                            f"data:image/png;base64,"
                                            f"{image_base64}"
                                        )
                                    }
                                },
                                {
                                    "type": "text",
                                    "text": PROMPT
                                }
                            ]
                        }
                    ],
                    max_tokens=MAX_TOKENS,
                    temperature=0.1
                )

                return response.choices[0].message.content

            except Exception as e:

                last_error = e

                print(
                    f"      重试 {retry + 1}/{RETRY_TIMES}"
                    f" 失败: {e}"
                )

                if retry < RETRY_TIMES - 1:
                    time.sleep(3)

        raise last_error

    def process_pdf(self, pdf_path):

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )

        output_path = (
            f"ocr_result_{timestamp}.txt"
        )

        doc = fitz.open(pdf_path)

        total_pages = len(doc)

        print("=" * 60)
        print(f"PDF: {pdf_path}")
        print(f"总页数: {total_pages}")
        print("=" * 60)

        with open(
            output_path,
            "w",
            encoding="utf-8"
        ) as f:

            for page_index in range(total_pages):

                print(
                    f"\n[{page_index + 1}/{total_pages}] "
                    f"开始处理..."
                )

                try:

                    page = doc.load_page(page_index)

                    image = self.render_page(
                        page,
                        dpi=DPI
                    )

                    print("   图片渲染完成")

                    page_text = self.recognize_image(
                        image
                    )

                    f.write(
                        f"\n\n{'='*60}\n"
                        f"第 {page_index+1} 页\n"
                        f"{'='*60}\n\n"
                    )

                    f.write(page_text)

                    f.flush()

                    print(
                        f"   ✅ 第 {page_index + 1} 页完成"
                    )

                except Exception as e:

                    print(
                        f"   ❌ 第 {page_index + 1} 页失败: {e}"
                    )

                    f.write(
                        f"\n\n{'='*60}\n"
                        f"第 {page_index+1} 页\n"
                        f"{'='*60}\n\n"
                        f"[识别失败]\n{e}\n"
                    )

                    f.flush()

        doc.close()

        print("\n")
        print("=" * 60)
        print("OCR完成")
        print(f"输出文件: {output_path}")
        print("=" * 60)

        return output_path


if __name__ == "__main__":

    if not API_KEY:
        raise ValueError(
            "请设置环境变量 SILICONFLOW_API_KEY"
        )

    if not os.path.exists(PDF_PATH):
        raise FileNotFoundError(
            f"文件不存在: {PDF_PATH}"
        )

    ocr = SiliconFlowOCR(
        api_key=API_KEY,
        model_name=MODEL_NAME
    )

    ocr.process_pdf(PDF_PATH)