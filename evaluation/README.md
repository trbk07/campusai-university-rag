# Evaluation

- [Kết quả đầy đủ gần nhất: 15/24 = 62,5%](campusai-current-accuracy-20261126/report.md). Bộ này dùng Gemini trước khi bổ sung key Groq/OpenRouter; video chỉ ghi được một phần phiên.
- [Kiểm chứng tích hợp multi-provider](multi-provider-20261126/report.md).
- Baseline gần nhất được giữ tại `campusai-current-accuracy-20261124/` và `campusai-current-accuracy-20261125/`.
- Các sửa lỗi đang làm tiếp và sổ khóa gốc được giữ trong `results/`; các fixture phục vụ regression vẫn được giữ tại đường dẫn cần thiết.

Lịch sử cũ được nén không mất dữ liệu vào `archive/historical-*.zip`, đối chiếu SHA-256 qua `archive/manifest.json`. ZIP chỉ lưu local, không đưa lên Git. Các journal khóa câu hỏi được giữ riêng tại `archive/journals/` để công cụ kiểm tra câu hỏi vẫn tìm thấy.

Archive lịch sử chỉ nằm trên máy chủ dự án; bản clone Git chỉ chứa fixture regression cần thiết và báo cáo gọn đã chọn. Cần bản archive local để dùng lệnh khôi phục lịch sử bên dưới.

Khôi phục một thư mục lịch sử khi cần xem báo cáo hoặc tái lập:

```powershell
.venv\Scripts\python.exe -m scripts.release.archive_evaluations --restore evaluation/TEN_THU_MUC_CU
```

Lệnh kiểm tra hash và không ghi đè file hiện có khác nội dung. Liên kết trong tài liệu lịch sử có thể cần khôi phục thư mục tương ứng trước khi mở.

Video chưa được chủ dự án xác nhận đã xem vẫn được giữ local, không đưa lên Git. Tổng kết dung lượng và kiểm chứng lần dọn này nằm tại `archive/cleanup.json`.
