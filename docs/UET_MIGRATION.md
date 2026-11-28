# Chuyển CampusAI sang tư vấn tuyển sinh UET

Mốc rollback cho runtime cũ là commit `4eba88241c7fe4d2742d1c84d472ec0a3c59786c`. Dữ liệu crawl được ghi dưới `data/uet/`, tách khỏi thư viện và chỉ mục hiện tại. Remote phát hành là `origin`, trỏ đến `trbk07/campusai-university-rag`.

| Thành phần | Quyết định |
| --- | --- |
| `scripts/operations/serve.py`, `src/campusai/web.py`, `api.py` | Runtime hiện dùng WSGI. Tái sử dụng khởi động, health và query. Khi chuyển sang UET, khóa route upload, xóa, feedback và metrics ở backend trước khi phát hành. |
| `ingestion/pipeline.py`, `chunker.py`, `table_extractor.py` | Tái sử dụng trích xuất PDF và provenance trang. Cần bổ sung HTML với heading và cấu trúc hàng/cột, ưu tiên văn bản gốc. |
| `retrieval/bm25_index.py`, `dense_index.py`, `fusion.py` | Dùng lại BM25, BGE-M3 và RRF. Revision encoder được pin tại `configs/local/dense-manifest.json`. |
| `rag/`, `llm/`, `ui/` | Tái sử dụng pipeline nhà cung cấp, grounding, schema và chat. Loại routing chuyên học vụ và luồng quản lý PDF khỏi đường chạy UET khi xác minh đủ các đường gọi. |
| `evaluation/`, `benchmarks/`, journal đã lưu | Giữ bằng chứng lịch sử phục vụ tái lập và kiểm soát câu hỏi đã khóa. Đo UET trên bank riêng. |

Baseline trên working tree đầu phiên chạy `.venv/Scripts/python.exe -m pytest -q tests -p no:cacheprovider --basetemp .tmp/pytest-uet-d1` và đạt 3.382 test. Secret scan pass. Không có yêu cầu inference nào được gửi trong đợt thu thập này. Kết quả baseline áp dụng cho runtime cũ.
