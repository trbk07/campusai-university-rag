# Nguồn chính thức cho CampusAI UET

Thu thập offline bằng `uv run --extra crawl python -m scripts.operations.crawl_uet data/uet/crawl-YYYYMMDD`. Dùng thư mục mới cho mỗi snapshot. Có thể thêm `--resume` sau khi tiến trình cũ đã dừng để đọc lại các trang đã lưu, tìm thêm liên kết và thử lại URL bị lỗi. Script đọc sitemap của cổng tuyển sinh, duyệt mục Đại học trên website UET và lưu HTML cùng tệp đính kèm được liên kết. Snapshot nằm ngoài Git. Nhật ký `crawl.jsonl` ghi URL, kiểu nội dung, thời điểm tải, SHA-256 và lỗi theo từng lượt truy cập.

Phạm vi thu thập gồm các mùa tuyển sinh đại học chính quy 2020–2026 và các công bố dự kiến có thẩm quyền cho mùa 2027. Danh mục ưu tiên ghi nguồn đã đọc được ngày 28/11/2026. Một nguồn chỉ được kích hoạt sau khi lưu bản gốc, băm SHA-256 và đối chiếu nội dung trích xuất.

| Phạm vi | Nguồn | Cần kiểm tra khi nhập dữ liệu |
| --- | --- | --- |
| Ngành, mã ngành, phương thức, học phí | [Thông tin tuyển sinh 2026 cập nhật, Quyết định 659/QĐ-ĐHCN](https://tuyensinh.uet.vnu.edu.vn/wp-content/images/Thong-tin-tuyen-sinh-DHCQ-nam-2026-cap-nhat.pdf) | Giữ trang vật lý, mã chương trình, đơn vị tiền và năm học áp dụng trong từng dòng. |
| Điều chỉnh sau quyết định tháng 4 | [Thông báo điều chỉnh, cập nhật thông tin tuyển sinh 2026](https://tuyensinh.uet.vnu.edu.vn/gioithieu/thong-bao-dieu-chinh-cap-nhat-thong-tin-tuyen-sinh-dai-hoc-2026/) | Gắn thay đổi với đúng mục và ngày có hiệu lực. Điều kiện học bổng phải theo thông báo áp dụng cụ thể. |
| Ngưỡng đầu vào, quy đổi HSA | [Thông báo ngưỡng bảo đảm chất lượng đầu vào và quy đổi điểm 2026](https://tuyensinh.uet.vnu.edu.vn/uncategorized/thong-bao-nguong-bao-dam-chat-luong-dau-vao-va-quy-doi-diem-trong-xet-tuyen-dhcq-nam-2026/) | Lưu nhãn thang điểm, khoảng quy đổi, chú thích điểm ưu tiên và các bảng đính kèm. |
| Điểm trúng tuyển | [Thông báo điểm trúng tuyển 2026](https://tuyensinh.uet.vnu.edu.vn/uncategorized/thong-bao-diem-trung-tuyen-dai-hoc-chinh-quy-vao-truong-dai-hoc-cong-nghe-dhqghn-nam-2026/) | Đối chiếu mã ngành, tên ngành và điểm từng dòng với [bản công bố trên website trường](https://uet.vnu.edu.vn/truong-dai-hoc-cong-nghe-dhqghn-cong-bo-diem-chuan-dai-hoc-chinh-quy-nam-2026/). |
| Đăng ký xét tuyển | [Thông báo mở cổng đăng ký hồ sơ 2026](https://uet.vnu.edu.vn/mo-cong-dang-ky-ho-so-xet-tuyen-dai-hoc-chinh-quy-nam-2026/) | Giữ đối tượng, cửa sổ đăng ký và các bước của từng phương thức. |
| Nhập học và minh chứng | [Hướng dẫn nhập học và nộp minh chứng 2026 cập nhật](https://tuyensinh.uet.vnu.edu.vn/uncategorized/huong-dan-nhap-hoc-va-nop-minh-chung-xet-tuyen-dhcq-nam-2026/) | Đối chiếu cả trang hướng dẫn nhập học được liên kết và dòng minh chứng tương ứng từng phương thức. |

Tên website hiển thị năm 2026 cả trên một số bài cũ. Xác định năm áp dụng từ tiêu đề và nội dung từng văn bản. Học phí tạm thu lúc nhập học và học phí chương trình cần metadata riêng vì chúng trả lời hai câu hỏi khác nhau.

## Nguồn lịch sử và công bố dự kiến

| Mùa | Nguồn | Phạm vi |
| --- | --- | --- |
| 2020 | [Đề án tuyển sinh](https://tuyensinh.uet.vnu.edu.vn/uncategorized/de-an-tuyen-sinh-nam-2020/) | Mã nhóm ngành, tổ hợp, chỉ tiêu và học phí dự kiến. |
| 2020 | [Phương thức và nguyên tắc xét tuyển](https://tuyensinh.uet.vnu.edu.vn/tin-tuyen-sinh/phuong-thuc-tuyen-sinh-va-nguyen-tac-xet-tuyen-dh-chinh-quy-nam-2020-2/) | Điều kiện theo nhóm chương trình, thời hạn chứng chỉ và ngưỡng. |
| 2020 | [Điểm chuẩn UET](https://uet.vnu.edu.vn/truong-dai-hoc-cong-nghe-cong-bo-diem-chuan-dai-hoc-chinh-quy-nam-2020/) | Điểm trúng tuyển theo kết quả thi THPT và hướng dẫn nhập học được liên kết. |
| 2021 | [Đề án tuyển sinh](https://tuyensinh.uet.vnu.edu.vn/tra-cuu/de-an-tuyen-sinh-nam-2021/) | Điều kiện mùa 2021 và số liệu tham chiếu có năm áp dụng riêng. |
| 2022 | [Đề án tuyển sinh](https://tuyensinh.uet.vnu.edu.vn/tra-cuu/de-an-tuyen-sinh-nam-2022/) | Học phí theo chương trình và năm học. Bảng tổng kết có cột năm 2020 riêng, dùng để đối chiếu ảnh điểm chuẩn năm 2020. |
| 2024 | [Đề án tuyển sinh](https://tuyensinh.uet.vnu.edu.vn/wp-content/images/QHI_De-an-TS-DHCQ-nam-2024.pdf) | Chỉ tiêu tuyển sinh và số đã nhập học được ghi ở các cột riêng. |
| 2027 | [Định hướng HSA tại hội nghị ngày 31/07/2026](https://vnu.edu.vn/hsa-2026-dhqghn-tiep-tuc-nang-cao-chat-luong-ky-thi-danh-gia-nang-luc-theo-huong-chuan-hoa-hien-dai-post40331.html) | ĐHQGHN xác nhận các nội dung về kỳ thi HSA 2027 đang được nghiên cứu và lấy ý kiến. Gắn với phạm vi kỳ thi HSA và trạng thái dự kiến. |

Đến ngày 28/11/2026, lượt rà soát trên cổng tuyển sinh và website UET chưa tìm thấy đề án hoặc phương án tuyển sinh riêng của UET cho mùa 2027. Học phí ghi cho năm học 2026–2027 trong đề án 2026 thuộc hồ sơ của mùa 2026.

## Kiểm tra bản gốc và trích xuất ban đầu

Snapshot ngày 28/11/2026 có 711 URL trong nhật ký sau hai lượt thu thập. Có 702 phản hồi lưu được gồm 492 HTML, 34 PDF, 2 Word và 174 ảnh. 9 URL trả 404. SHA-256 của nhật ký `data/uet/crawl-20261128/crawl.jsonl` là `cebd9226b117f80f4cce38a017dc8f9f9dc13ef098e94787c872351ec0522aa3`. Số lượng này phản ánh lượt thu thập; coverage tuyển sinh cần được xét riêng theo năm, chủ đề và chất lượng trích xuất.

- Quyết định 659/QĐ-ĐHCN có 11 trang vật lý. Cả 11 trang đọc được chữ gốc; bảng học phí ở trang 10–11 cần đối chiếu các ô gộp theo bố cục PDF. SHA-256 `f60cf76391aa687b61eb89f6c535a681f422e43007a7ad7e5c4f6d79daf4634b`.
- Bảng HTML điểm trúng tuyển 2026 có 20 dòng chương trình và sáu cột. Bộ đọc giữ nhóm ngành gộp ba dòng và các ghi chú về tiêu chí phụ. Đã đối chiếu vị trí mã CN4 và giá trị 26,13 sau khi mở rộng ô gộp. SHA-256 `3b45607a46d62f59958d914f0c1c3018e3884812064dff2981983b4d906f1487`.
- Đề án 2020 và thông báo điểm chuẩn 2020 đã có bản HTML gốc trong snapshot. Thông báo điểm chuẩn nhúng bảng dưới dạng ảnh. SHA-256 của đề án là `6b4cbe5f322d4d310820fb6eab9c86afbe58e41fe8943181d18f06868156eaa7`; của thông báo điểm chuẩn là `726cc468ac4f562300248e7bd68071117d142f285c4110c50a42be83797093a2`.
- Đã đối chiếu trực tiếp 11 dòng trong [ảnh bảng thứ nhất](https://uet.vnu.edu.vn/wp-content/uploads/2020/10/cats-1.jpg) và [ảnh bảng chương trình chất lượng cao](https://uet.vnu.edu.vn/wp-content/uploads/2020/10/Dc-1.jpg). Dữ liệu đã chép và băm nguồn nằm trong `data/uet/review/2020-cutoff.json`, gồm mã nhóm ngành, điểm và điều kiện tiếng Anh khi được nêu.
- Bảng 2 trong đề án 2022 có 17 cột sau khi mở rộng ô gộp. Đã kiểm riêng tiêu đề cột THPT của năm 2020 và 2021 cùng dòng CN1. SHA-256 của bản HTML là `d6363dfc7181c3e6d9cb02bd57011a9d0129250f4e8a1e58ab1d76154ad795fe`.
- Bản gốc bài ĐHQGHN về định hướng HSA 2027 đã lưu với SHA-256 `adb44958a132fe2c2b35d603ec98112c255f576f26f647468068ac306e022687`. Tóm tắt đã kiểm tra và trạng thái dự kiến nằm trong `data/uet/review/2027-hsa-outlook.json`. Nguồn này chỉ hỗ trợ nội dung về kỳ thi HSA dự kiến.

## Chỉ mục thử nghiệm

`configs/uet_index_pilot.json` chọn nguồn điểm chuẩn 2021–2026 và hai đoạn về định hướng HSA 2027 theo URL, mã băm bản gốc và vị trí trong tài liệu. Với 2021, trình dựng dùng riêng cột THPT dưới tiêu đề năm 2021 trong Bảng 2 của đề án 2022. Dòng CN1 đã được kiểm lại và chỉ chứa điểm THPT 2021 là 28,75. Chỉ mục có 112 bản ghi và vector BGE-M3 1.024 chiều. Mã băm corpus là `b9c487ac7b589232f0cf50db37f60fca3dab670584397b270124a2c374cf8bad`.

```powershell
uv run --extra crawl --extra feasibility python -m scripts.operations.build_uet_index configs/uet_index_pilot.json data/uet/crawl-20261128/raw data/uet/index-pilot-historical --model models/bge-m3/5617a9f61b028005a4858fdac845db406aefb181
```

Kiểm tra offline trên chỉ mục đời đầu đã tìm được CN4 trong top 3 cho 2025 và 2026, mỗi lượt chỉ trả nguồn của năm đó. Bộ lọc 2027 trả nguồn cho chủ đề HSA và không trả dữ liệu cho chủ đề điểm chuẩn. Các kiểm tra này phục vụ phát triển; phạm vi các chủ đề và nguồn ảnh 2020 vẫn cần hoàn thiện trước khi phát hành.
