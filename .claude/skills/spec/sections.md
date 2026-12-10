# Mục lục đặc tả v3.6 kèm số dòng

File: `docs/spec/tiktok_smart_video_factory_v3_6.md` (5241 dòng). Đọc một mục: Read(file, offset=<dòng đầu>, limit=<dòng cuối − dòng đầu>).

| Dòng đầu | Dòng cuối | Mục |
|---:|---:|---|
| 1 | 2 | ĐẶC TẢ KỸ THUẬT TỔNG THỂ (TECHNICAL SPECIFICATION) |
| 3 | 83 | Pool-Based Smart Video Factory v3.6 |
| 84 | 183 | 1. Mục tiêu, phạm vi và nguyên tắc thiết kế |
| 86 | 103 | &nbsp;&nbsp;1.1. Mục tiêu chính |
| 104 | 124 | &nbsp;&nbsp;1.2. Hai phương thức sản xuất |
| 125 | 144 | &nbsp;&nbsp;1.3. Nguyên tắc thiết kế |
| 145 | 154 | &nbsp;&nbsp;1.4. Ngoài phạm vi MVP |
| 155 | 183 | &nbsp;&nbsp;1.5. Yêu cầu hệ thống và truy vết |
| 184 | 286 | 2. KPI và yêu cầu phi chức năng (NFR) |
| 188 | 204 | &nbsp;&nbsp;2.1. KPI cấp hệ thống |
| 205 | 232 | &nbsp;&nbsp;2.2. KPI chi phí và tốc độ |
| 233 | 244 | &nbsp;&nbsp;2.3. Các chỉ số chất lượng |
| 245 | 252 | &nbsp;&nbsp;2.4. Tính ổn định |
| 253 | 270 | &nbsp;&nbsp;2.5. KPI Discovery và Evaluation |
| 271 | 286 | &nbsp;&nbsp;2.6. KPI pilot 100 video |
| 287 | 407 | 3. Kiến trúc tổng thể và luồng dữ liệu |
| 289 | 374 | &nbsp;&nbsp;3.1. Luồng end-to-end |
| 375 | 391 | &nbsp;&nbsp;3.2. Ba tầng hệ thống |
| 392 | 407 | &nbsp;&nbsp;3.3. Nguyên tắc pipeline theo stage |
| 408 | 568 | 4. Module 0 – Product Intelligence & Search Query Planner |
| 412 | 424 | &nbsp;&nbsp;4.1. Đầu vào sản phẩm |
| 425 | 452 | &nbsp;&nbsp;4.2. `product_profile.json` |
| 453 | 467 | &nbsp;&nbsp;4.3. Product Claims & Evidence |
| 468 | 496 | &nbsp;&nbsp;4.4. Search Query Expansion |
| 497 | 504 | &nbsp;&nbsp;4.5. Đầu ra |
| 505 | 568 | &nbsp;&nbsp;4.6. J1 – Chuẩn hóa mặt hàng và hồ sơ danh mục |
| 569 | 977 | 5. Module 1 – Trend Discovery & Video Collector |
| 577 | 614 | &nbsp;&nbsp;5.1. Nguồn dữ liệu và adapter |
| 615 | 715 | &nbsp;&nbsp;5.2. Provider interface |
| 716 | 734 | &nbsp;&nbsp;5.3. `yt-dlp` và nguồn D7 – tải video tham khảo để phân tích |
| 735 | 767 | &nbsp;&nbsp;5.4. Hai chế độ vận hành và discovery modes |
| 768 | 791 | &nbsp;&nbsp;5.5. Metadata chuẩn hóa |
| 792 | 821 | &nbsp;&nbsp;5.6. Metric snapshots (J5) |
| 822 | 846 | &nbsp;&nbsp;5.7. Deduplication và gom cụm reup (J3) |
| 847 | 861 | &nbsp;&nbsp;5.8. Quyền và provenance |
| 862 | 918 | &nbsp;&nbsp;5.9. Discovery orchestration (J0, J2) |
| 919 | 977 | &nbsp;&nbsp;5.10. Discovery acceptance artifact |
| 978 | 1189 | 6. Module 2 – Product Relevance & Trend Ranking Engine |
| 982 | 994 | &nbsp;&nbsp;6.1. Các điểm độc lập |
| 995 | 1015 | &nbsp;&nbsp;6.2. Product relevance classes |
| 1016 | 1028 | &nbsp;&nbsp;6.3. J4 – Lọc cứng |
| 1029 | 1050 | &nbsp;&nbsp;6.4. Chỉ số doanh số và tăng trưởng |
| 1051 | 1070 | &nbsp;&nbsp;6.5. J6 – Nhóm so sánh và TrendScore |
| 1071 | 1088 | &nbsp;&nbsp;6.6. J7 – Nhãn xu hướng |
| 1089 | 1110 | &nbsp;&nbsp;6.7. J7 – Danh sách đầu ra |
| 1111 | 1125 | &nbsp;&nbsp;6.8. Creative Transfer Score |
| 1126 | 1156 | &nbsp;&nbsp;6.9. Relevance score và transfer score có thể giải thích |
| 1157 | 1189 | &nbsp;&nbsp;6.10. Ranking policy và shortlist pseudocode |
| 1190 | 1809 | 7. Module 2B – Video Evaluation Engine |
| 1196 | 1216 | &nbsp;&nbsp;7.1. Định nghĩa video tốt |
| 1217 | 1248 | &nbsp;&nbsp;7.2. Kiến trúc ba tầng và công thức điểm |
| 1249 | 1316 | &nbsp;&nbsp;7.3. J8a – Trích đặc trưng nội dung |
| 1317 | 1343 | &nbsp;&nbsp;7.4. J8b – Chấm theo hồ sơ đánh giá |
| 1344 | 1380 | &nbsp;&nbsp;7.5. Cổng tuân thủ chung |
| 1381 | 1424 | &nbsp;&nbsp;7.6. Thư viện tiêu chí lõi |
| 1383 | 1424 | &nbsp;&nbsp;&nbsp;&nbsp;16 tiêu chí chấm điểm |
| 1425 | 1443 | &nbsp;&nbsp;7.7. Phân loại mặt hàng theo 5 trục |
| 1444 | 1518 | &nbsp;&nbsp;7.8. Hồ sơ đánh giá mẫu cho 7 nhóm mặt hàng |
| 1519 | 1538 | &nbsp;&nbsp;7.9. Quy trình 8 bước dựng bộ đánh giá cho một mặt hàng |
| 1539 | 1617 | &nbsp;&nbsp;7.10. Ngưỡng, nhãn kết luận và cách ra quyết định |
| 1618 | 1675 | &nbsp;&nbsp;7.11. Hiệu chỉnh, kiểm định và J10 |
| 1676 | 1727 | &nbsp;&nbsp;7.12. J9 – Insight cấp danh mục và báo cáo |
| 1728 | 1809 | &nbsp;&nbsp;7.13. Hợp đồng dữ liệu của Module 2B |
| 1810 | 1952 | 8. Module 3 – Video Deconstructor & Creative Blueprint |
| 1816 | 1857 | &nbsp;&nbsp;8.1. Quy trình phân tích nhiều tầng |
| 1858 | 1923 | &nbsp;&nbsp;8.2. Cấu trúc Creative Blueprint |
| 1924 | 1931 | &nbsp;&nbsp;8.3. Blueprint library |
| 1932 | 1939 | &nbsp;&nbsp;8.4. Output |
| 1940 | 1952 | &nbsp;&nbsp;8.5. Quy tắc chọn nguồn cho Blueprint |
| 1953 | 2096 | 9. Module 4 – Asset Pool, Footage Indexing & Character Library |
| 1955 | 2022 | &nbsp;&nbsp;9.1. Pipeline A – Footage Pool Ingestion |
| 2023 | 2049 | &nbsp;&nbsp;9.2. Clip role taxonomy |
| 2050 | 2064 | &nbsp;&nbsp;9.3. Asset rights metadata |
| 2065 | 2084 | &nbsp;&nbsp;9.4. Pipeline B – Character Library |
| 2085 | 2096 | &nbsp;&nbsp;9.5. Product reference pack cho Pipeline B |
| 2097 | 2407 | 10. Module 5 – Video Genome & Evolution Engine |
| 2101 | 2108 | &nbsp;&nbsp;10.1. Phân biệt Zero-shot và Genetic Algorithm |
| 2109 | 2139 | &nbsp;&nbsp;10.2. Video Genome |
| 2140 | 2166 | &nbsp;&nbsp;10.3. Genome record |
| 2167 | 2188 | &nbsp;&nbsp;10.4. Initial Population – tạo thế hệ ban đầu |
| 2189 | 2217 | &nbsp;&nbsp;10.5. Mutation operators |
| 2218 | 2239 | &nbsp;&nbsp;10.6. Crossover operators |
| 2240 | 2315 | &nbsp;&nbsp;10.7. Fitness và Selection |
| 2316 | 2323 | &nbsp;&nbsp;10.8. Diversity và tránh premature convergence |
| 2324 | 2337 | &nbsp;&nbsp;10.9. Evolution modes |
| 2338 | 2356 | &nbsp;&nbsp;10.10. CLI đề xuất |
| 2357 | 2387 | &nbsp;&nbsp;10.11. Evolution loop pseudocode |
| 2388 | 2407 | &nbsp;&nbsp;10.12. Batch profile khởi điểm cho sản xuất nhiều nhưng rẻ |
| 2408 | 2688 | 11. Module 6 – LLM Director, Writer, Critic, Policy Guard & Model Gateway |
| 2410 | 2419 | &nbsp;&nbsp;11.1. Vai trò của LLM |
| 2420 | 2431 | &nbsp;&nbsp;11.2. Candidate retrieval trước khi gọi LLM |
| 2432 | 2442 | &nbsp;&nbsp;11.3. Constrained Decoding |
| 2443 | 2453 | &nbsp;&nbsp;11.4. Writer–Director workflow |
| 2454 | 2466 | &nbsp;&nbsp;11.5. Vietnamese speech budget |
| 2467 | 2493 | &nbsp;&nbsp;11.6. Policy Guard và Claim Guard |
| 2494 | 2512 | &nbsp;&nbsp;11.7. Critic rubric |
| 2513 | 2520 | &nbsp;&nbsp;11.8. Prefix caching và model specialization |
| 2521 | 2659 | &nbsp;&nbsp;11.9. Model Gateway |
| 2660 | 2688 | &nbsp;&nbsp;11.10. Cổng kiểm định model |
| 2689 | 2776 | 12. Pipeline A – Real Footage + AI Voiceover |
| 2693 | 2701 | &nbsp;&nbsp;12.1. Các format được hỗ trợ |
| 2702 | 2731 | &nbsp;&nbsp;12.2. Pipeline flow |
| 2732 | 2743 | &nbsp;&nbsp;12.3. Nguyên tắc hình trước, thoại sau |
| 2744 | 2752 | &nbsp;&nbsp;12.4. Audio-driven clip fitting |
| 2753 | 2765 | &nbsp;&nbsp;12.5. Mapping narration và visual |
| 2766 | 2776 | &nbsp;&nbsp;12.6. Output |
| 2777 | 2875 | 13. Pipeline B – Consistent AI Character |
| 2781 | 2789 | &nbsp;&nbsp;13.1. Character consistency |
| 2790 | 2819 | &nbsp;&nbsp;13.2. Pipeline flow |
| 2820 | 2833 | &nbsp;&nbsp;13.3. AI Character Genome |
| 2834 | 2850 | &nbsp;&nbsp;13.4. Product fidelity |
| 2851 | 2854 | &nbsp;&nbsp;13.5. Disclosure |
| 2855 | 2875 | &nbsp;&nbsp;13.6. Cost strategy for Pipeline B |
| 2876 | 2947 | 14. Shared Audio Engine |
| 2880 | 2898 | &nbsp;&nbsp;14.1. TTS adapter |
| 2899 | 2914 | &nbsp;&nbsp;14.2. Voice reference bank |
| 2915 | 2921 | &nbsp;&nbsp;14.3. Vietnamese text normalization |
| 2922 | 2928 | &nbsp;&nbsp;14.4. Silence trim và loudness |
| 2929 | 2935 | &nbsp;&nbsp;14.5. Forced alignment |
| 2936 | 2947 | &nbsp;&nbsp;14.6. SFX timing |
| 2948 | 3019 | 15. Shared Video Renderer – FFmpeg, ASS và Remotion |
| 2950 | 2961 | &nbsp;&nbsp;15.1. Default render profile |
| 2962 | 2973 | &nbsp;&nbsp;15.2. Visual normalization |
| 2974 | 2992 | &nbsp;&nbsp;15.3. Subtitle |
| 2993 | 3002 | &nbsp;&nbsp;15.4. Audio mix |
| 3003 | 3019 | &nbsp;&nbsp;15.5. Output package |
| 3020 | 3138 | 16. QA Gates, Rights Guard, Policy Guard và Fallback |
| 3022 | 3041 | &nbsp;&nbsp;16.1. Discovery QA |
| 3042 | 3051 | &nbsp;&nbsp;16.2. Blueprint QA |
| 3052 | 3059 | &nbsp;&nbsp;16.3. Pre-generation QA |
| 3060 | 3078 | &nbsp;&nbsp;16.4. Pre-render QA |
| 3079 | 3092 | &nbsp;&nbsp;16.5. Post-render QA |
| 3093 | 3116 | &nbsp;&nbsp;16.6. Human approval |
| 3117 | 3138 | &nbsp;&nbsp;16.7. Fallback |
| 3139 | 3228 | 17. Module 9 – Publishing & Channel Manager |
| 3143 | 3147 | &nbsp;&nbsp;17.1. Phạm vi |
| 3148 | 3156 | &nbsp;&nbsp;17.2. Thực thể |
| 3157 | 3163 | &nbsp;&nbsp;17.3. Quy tắc khớp kênh – sản phẩm |
| 3164 | 3174 | &nbsp;&nbsp;17.4. Đường đăng hợp lệ |
| 3175 | 3181 | &nbsp;&nbsp;17.5. Hàng chờ, hạn mức và lịch đăng |
| 3182 | 3195 | &nbsp;&nbsp;17.6. Kiểm tra trùng lặp trước khi đăng |
| 3196 | 3219 | &nbsp;&nbsp;17.7. Gói đăng |
| 3220 | 3228 | &nbsp;&nbsp;17.8. Sau khi đăng |
| 3229 | 3831 | 18. Database Design – SQLite |
| 3233 | 3812 | &nbsp;&nbsp;18.1. Các bảng chính |
| 3813 | 3831 | &nbsp;&nbsp;18.2. Schema notes |
| 3832 | 4162 | 19. Data Contracts – Pydantic v2 |
| 3834 | 3848 | &nbsp;&nbsp;19.1. Shared enums |
| 3849 | 3872 | &nbsp;&nbsp;19.2. Genome contract |
| 3873 | 3897 | &nbsp;&nbsp;19.3. Edit slot contract |
| 3898 | 3915 | &nbsp;&nbsp;19.4. Edit plan contract |
| 3916 | 4074 | &nbsp;&nbsp;19.5. Discovery & Evaluation contracts (v3.3) |
| 4075 | 4162 | &nbsp;&nbsp;19.6. Model Gateway contracts (v3.5) |
| 4163 | 4324 | 20. Repository Layout đề xuất |
| 4325 | 4440 | 21. CLI và vận hành end-to-end |
| 4423 | 4440 | &nbsp;&nbsp;21.1. Run manifest |
| 4441 | 4810 | 22. Low-Cost Production & Compute Strategy |
| 4443 | 4452 | &nbsp;&nbsp;22.1. Chiến lược nhiều tầng |
| 4453 | 4471 | &nbsp;&nbsp;22.2. Tái sử dụng và cache |
| 4472 | 4479 | &nbsp;&nbsp;22.3. Batch và concurrency |
| 4480 | 4508 | &nbsp;&nbsp;22.4. Hardware profiles |
| 4509 | 4533 | &nbsp;&nbsp;22.5. Sample budget configuration |
| 4534 | 4540 | &nbsp;&nbsp;22.6. Colab và persistence |
| 4541 | 4553 | &nbsp;&nbsp;22.7. Quy tắc hiệu quả của Discovery và Evaluation |
| 4554 | 4587 | &nbsp;&nbsp;22.8. Đơn giá tham chiếu |
| 4588 | 4630 | &nbsp;&nbsp;22.9. Mô hình tính credit và token |
| 4631 | 4688 | &nbsp;&nbsp;22.10. Ước tính 3 kịch bản (30 ngày) và đòn bẩy |
| 4689 | 4736 | &nbsp;&nbsp;22.11. Mẫu báo cáo chi phí |
| 4737 | 4749 | &nbsp;&nbsp;22.12. Quy tắc ngân sách và cảnh báo |
| 4750 | 4791 | &nbsp;&nbsp;22.13. Chi phí sản xuất trên mỗi video và trần chi phí |
| 4792 | 4810 | &nbsp;&nbsp;22.14. Chi phí pilot 100 video |
| 4811 | 4993 | 23. Roadmap triển khai và Definition of Done |
| 4815 | 4866 | &nbsp;&nbsp;23.1. Giai đoạn 1 – Pilot 100 video (làm ngay) |
| 4867 | 4987 | &nbsp;&nbsp;23.2. Giai đoạn 2 – Mở rộng sau pilot |
| 4988 | 4993 | &nbsp;&nbsp;23.3. Giai đoạn 3 – Các module vận hành |
| 4994 | 5072 | 24. Test plan và Acceptance Criteria tổng thể |
| 5073 | 5107 | 25. Quy tắc quyết định quan trọng |
| 5108 | 5115 | 26. Giai đoạn 3 – Các module vận hành (đặc tả sau) |
| 5116 | 5153 | 27. Giả định phải xác minh trước khi vận hành |
| 5154 | 5228 | 28. Nguồn tham khảo và ghi chú tuân thủ |
| 5229 | 5241 | 29. Kết luận thiết kế |
