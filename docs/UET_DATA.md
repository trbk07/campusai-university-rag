# Nguồn chính thức cho CampusAI UET

Thu thập offline bằng `uv run --extra crawl python -m scripts.operations.crawl_uet data/uet/crawl-YYYYMMDD`. Dùng thư mục mới cho mỗi snapshot. Có thể thêm `--resume` sau khi tiến trình cũ đã dừng để đọc lại các trang đã lưu, tìm thêm liên kết và thử lại URL bị lỗi. Script đọc sitemap của cổng tuyển sinh, duyệt mục Đại học trên website UET và lưu HTML cùng tệp đính kèm được liên kết. Snapshot nằm ngoài Git. Nhật ký `crawl.jsonl` ghi URL, kiểu nội dung, thời điểm tải, SHA-256 và lỗi theo từng lượt truy cập.

Đợt tuyển sinh đại học chính quy 2026 là phạm vi của danh mục nguồn đầu tiên. Các trang dưới đây đã đọc được qua công cụ tra cứu ngày 28/11/2026. Danh mục phục vụ thu thập. Corpus phát hành chỉ được kích hoạt sau khi lưu bản gốc, băm SHA-256 và đối chiếu nội dung trích xuất.

| Phạm vi | Nguồn | Cần kiểm tra khi nhập dữ liệu |
| --- | --- | --- |
| Ngành, mã ngành, phương thức, học phí | [Thông tin tuyển sinh 2026 cập nhật, Quyết định 659/QĐ-ĐHCN](https://tuyensinh.uet.vnu.edu.vn/wp-content/images/Thong-tin-tuyen-sinh-DHCQ-nam-2026-cap-nhat.pdf) | Giữ trang vật lý, mã chương trình, đơn vị tiền và năm học áp dụng trong từng dòng. |
| Điều chỉnh sau quyết định tháng 4 | [Thông báo điều chỉnh, cập nhật thông tin tuyển sinh 2026](https://tuyensinh.uet.vnu.edu.vn/gioithieu/thong-bao-dieu-chinh-cap-nhat-thong-tin-tuyen-sinh-dai-hoc-2026/) | Gắn thay đổi với đúng mục và ngày có hiệu lực. Điều kiện học bổng phải theo thông báo áp dụng cụ thể. |
| Ngưỡng đầu vào, quy đổi HSA | [Thông báo ngưỡng bảo đảm chất lượng đầu vào và quy đổi điểm 2026](https://tuyensinh.uet.vnu.edu.vn/uncategorized/thong-bao-nguong-bao-dam-chat-luong-dau-vao-va-quy-doi-diem-trong-xet-tuyen-dhcq-nam-2026/) | Lưu nhãn thang điểm, khoảng quy đổi, chú thích điểm ưu tiên và các bảng đính kèm. |
| Điểm trúng tuyển | [Thông báo điểm trúng tuyển 2026](https://tuyensinh.uet.vnu.edu.vn/uncategorized/thong-bao-diem-trung-tuyen-dai-hoc-chinh-quy-vao-truong-dai-hoc-cong-nghe-dhqghn-nam-2026/) | Đối chiếu mã ngành, tên ngành và điểm từng dòng với [bản công bố trên website trường](https://uet.vnu.edu.vn/truong-dai-hoc-cong-nghe-dhqghn-cong-bo-diem-chuan-dai-hoc-chinh-quy-nam-2026/). |
| Đăng ký xét tuyển | [Thông báo mở cổng đăng ký hồ sơ 2026](https://uet.vnu.edu.vn/mo-cong-dang-ky-ho-so-xet-tuyen-dai-hoc-chinh-quy-nam-2026/) | Giữ đối tượng, cửa sổ đăng ký và các bước của từng phương thức. |
| Nhập học và minh chứng | [Hướng dẫn nhập học và nộp minh chứng 2026 cập nhật](https://tuyensinh.uet.vnu.edu.vn/uncategorized/huong-dan-nhap-hoc-va-nop-minh-chung-xet-tuyen-dhcq-nam-2026/) | Đối chiếu cả trang hướng dẫn nhập học được liên kết và dòng minh chứng tương ứng từng phương thức. |

Tên website hiển thị năm 2026 cả trên một số bài cũ. Xác định năm áp dụng từ tiêu đề và nội dung từng văn bản. Học phí tạm thu lúc nhập học và học phí chương trình cần metadata riêng vì chúng trả lời hai câu hỏi khác nhau. Các năm còn lại chưa nằm trong danh mục đã rà soát.
