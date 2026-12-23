// Chạy trước mọi module khác của OpenReel khi mở từ Xưởng Dựng (?xuong=<mã dự án>).
export const maXuong = new URLSearchParams(window.location.search).get("xuong");

if (maXuong) {
  // Mặc định tiếng Việt; người dùng đổi trong phần cài đặt của trình sửa thì giữ lựa chọn đó.
  if (!localStorage.getItem("openreel.language")) localStorage.setItem("openreel.language", "vi");
  // Mở từ Xưởng là vào thẳng video cần sửa, không qua màn chào. Vẫn xem lại được trong mục Trợ giúp.
  if (!localStorage.getItem("openreel-onboarding-complete")) {
    localStorage.setItem("openreel-onboarding-complete", "true");
  }
  if (!window.location.hash.startsWith("#/editor")) window.location.hash = "#/editor";
}
