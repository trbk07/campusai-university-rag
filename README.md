# CampusAI — UET Admissions Assistant

Trợ lý tiếng Việt về tuyển sinh đại học chính quy của Trường Đại học Công nghệ, ĐHQGHN (VNU-UET). CampusAI là dự án sinh viên độc lập. Cổng tuyển sinh chính thức do UET quản lý. [Cổng tuyển sinh UET](https://tuyensinh.uet.vnu.edu.vn/)

[![CI](https://github.com/trbk07/campusai-university-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/trbk07/campusai-university-rag/actions/workflows/ci.yml)

## Trạng thái dự án

CampusAI đang xây dựng kho nguồn chính thức cho các mùa tuyển sinh 2020–2026, cùng thông tin dự kiến cho mùa 2027 khi có nguồn xác minh. Phạm vi gồm ngành, điểm chuẩn, phương thức, học phí và thủ tục. Chỉ mục thử nghiệm hiện phục vụ kiểm tra truy xuất offline. Website UET công khai, kết quả nghiệm thu chất lượng và link demo HTTPS vẫn đang được triển khai. Phần giao diện dưới đây là thiết kế. [Nguồn và bằng chứng](docs/UET_DATA.md) · [Lộ trình](plan.md)

![Thiết kế giao diện CampusAI UET trên desktop](docs/design/desktop-welcome.png)

## Dữ liệu và truy xuất

- Nguồn HTML, PDF và ảnh công khai được lưu theo snapshot. Dữ liệu đã kiểm giữ URL, SHA-256, năm áp dụng và vị trí trong nguồn.
- BM25 và BGE-M3 tìm ứng viên trong phạm vi năm rồi hợp nhất thứ hạng bằng RRF. Bài về HSA 2027 mang trạng thái dự kiến và chỉ được truy xuất trong phạm vi kỳ thi HSA khi người dùng chọn năm đó.
- Kho dữ liệu, lệnh dựng chỉ mục offline và các khoảng trống được ghi trong tài liệu dữ liệu. [Hướng dẫn dựng chỉ mục](docs/UET_DATA.md)

## Phát triển

Cài Python 3.11–3.14 và uv, sau đó chạy kiểm thử offline.

```powershell
uv sync --locked --extra dev --extra crawl
uv run --no-sync python -m pytest -q tests
uv run --no-sync python -m scripts.dev.secret_scan
```

Lộ trình chuyển đổi liệt kê các thành phần tái sử dụng và tình trạng runtime cũ. Bằng chứng đánh giá VDT phục vụ đối soát lịch sử. [Ghi chú chuyển đổi](docs/UET_MIGRATION.md) · [Báo cáo baseline VDT](docs/VDT_BASELINE_20261127.md)
