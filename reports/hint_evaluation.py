"""Chỉ số mô tả cho nhóm thử nghiệm và các lần sửa lỗi."""

from statistics import median

from experiments.trials import PHASES

SOURCES = ("Cố định", "AI", "Dự phòng")
COMPARISON_LABELS = {
    "group": "Nhóm phân công", "joined": "Người tham gia", "finished": "Người hoàn thành",
    "paired_people": "Người có cặp đủ", "paired": "Cặp người–kỹ năng đủ",
    "pre_rate": "Đạt trước (%)", "post_rate": "Đạt sau (%)", "gain": "Chênh lệch (điểm %)",
    "improved": "Chưa đạt → Đạt", "declined": "Đạt → Chưa đạt",
    "practice_traced": "Lượt luyện có nhật ký", "episodes": "Đợt sai ghi được",
    "hinted": "Đợt sai có mở gợi ý", "repaired_hinted": "Sửa đúng sau gợi ý",
    "hinted_rate": "Sửa đúng / đợt có gợi ý (%)",
    "median_attempts": "Trung vị lượt nộp đến khi sửa đúng",
    "unfinished_hinted": "Có gợi ý, còn đang sửa",
    "skipped_hinted": "Có gợi ý, đã bỏ qua",
    "fixed": "Lượt mở gợi ý cố định", "ai": "Lượt AI thực sự chọn",
    "fallback": "Lượt dùng gợi ý dự phòng", "ai_rate": "AI chọn / (AI chọn + dự phòng) (%)",
}

EPISODE_LABELS = {
    "participant": "Mã ẩn danh", "group": "Nhóm phân công", "skill_code": "Mã kỹ năng",
    "skill": "Kỹ năng", "problem_id": "Mã bài luyện", "error_code": "Mã lỗi ban đầu",
    "first_wrong": "Lượt nộp sai đầu tiên", "repair_attempt": "Lượt nộp đã sửa đúng",
    "attempts_to_repair": "Số lượt nộp để sửa đúng", "outcome": "Kết quả sửa",
    "exposure": "Nguồn gợi ý đã dùng", "fixed": "Lượt cố định", "ai": "Lượt AI chọn",
    "fallback": "Lượt dự phòng",
}
EXPOSURE_LABELS = {
    "group": "Nhóm phân công", "exposure": "Nguồn gợi ý đã dùng",
    "episodes": "Đợt sai ghi được", "repaired": "Đã sửa đúng",
    "unfinished": "Còn đang sửa", "skipped": "Đã bỏ qua",
}
METHOD_NOTES = (
    "Nhóm là phân công lúc tham gia. Một lượt chọn AI dự phòng vẫn thuộc nhóm AI.",
    "Cặp trước–sau có đủ hai kết quả cho cùng một người và mã kỹ năng.",
    "Đợt sai bắt đầu ở lần nộp sai toán đầu tiên và kết thúc khi có bước đúng hoặc khi bỏ qua.",
    "Gợi ý được tính trong khoảng từ lúc sai đến lúc sửa đúng, bỏ qua hoặc thời điểm xuất báo cáo.",
    "Tỷ lệ sửa đúng dùng mọi đợt có gợi ý đã ghi, gồm cả đợt bỏ qua và còn đang sửa.",
    "Trung vị chỉ tính trên các đợt có gợi ý và đã sửa đúng. Đếm lượt nộp hợp lệ sau lần sai đầu tiên, gồm bước lặp.",
    "Bước lặp và lỗi nhập không được xem là đã sửa đúng. Lỗi nhập không làm tăng số lượt nộp hợp lệ.",
    "Tỷ lệ AI chọn lấy số lượt AI chọn chia cho tổng số lượt AI chọn và dự phòng.",
    "Đợt thiếu nhật ký chi tiết chỉ đóng góp vào các chỉ số có dữ liệu. Ô trống nghĩa là không có mẫu số.",
    "Bảng mô tả kết quả quan sát được. Việc mở gợi ý hay dùng dự phòng không phải là phân nhóm thực nghiệm.",
)


def repair_episodes(events, *, phase=PHASES["practice"], skip_action="Bỏ qua bài luyện"):
    episodes = []
    active = {}
    counts = dict(zip(SOURCES, ("fixed", "ai", "fallback")))
    for event in sorted(events, key=lambda row: (row["participant"], row["sequence"])):
        if event["phase"] != phase:
            continue
        key = (event["participant"], event["skill_code"], event["problem_id"])
        action, status = event["action"], event.get("status")
        episode = active.get(key)
        if action == "Nộp biểu thức" and status == "incorrect" and episode is None:
            episode = {label: event.get(label) for label in ("participant", "group", "skill_code", "skill", "problem_id", "error_code")}
            episode.update(first_wrong=event["attempt"], repair_attempt=None, attempts_to_repair=None,
                           outcome="Còn đang sửa", fixed=0, ai=0, fallback=0)
            active[key] = episode
            episodes.append(episode)
        elif episode is not None:
            if action == "Mở gợi ý" and event.get("source") in counts:
                episode[counts[event["source"]]] += 1
            elif action == "Nộp biểu thức" and status in ("continue", "complete"):
                episode.update(repair_attempt=event["attempt"],
                               attempts_to_repair=event["attempt"] - episode["first_wrong"], outcome="Đã sửa đúng")
                del active[key]
            elif action == skip_action:
                episode["outcome"] = "Đã bỏ qua"
                del active[key]
    for episode in episodes:
        seen = [source for source in SOURCES if episode[counts[source]]]
        episode["exposure"] = " + ".join(seen) if seen else "Chưa mở"
    return episodes


def percent(numerator, denominator):
    return round(100 * numerator / denominator, 1) if denominator else None


def hint_evaluation(progress, outcomes, events):
    episodes = repair_episodes(events)
    comparison, exposure = [], []
    for group_row in progress:
        group = group_row["group"]
        paired = [
            row for row in outcomes
            if row["group"] == group and row["pre"] in ("Đạt", "Chưa đạt") and row["post"] in ("Đạt", "Chưa đạt")
        ]
        pre_pass = sum(row["pre"] == "Đạt" for row in paired)
        post_pass = sum(row["post"] == "Đạt" for row in paired)
        errors = [episode for episode in episodes if episode["group"] == group]
        hinted = [episode for episode in errors if episode["exposure"] != "Chưa mở"]
        repaired = [episode for episode in hinted if episode["outcome"] == "Đã sửa đúng"]
        comparison.append({
            **group_row,
            "paired_people": len({row["participant"] for row in paired}), "paired": len(paired),
            "pre_rate": percent(pre_pass, len(paired)),
            "post_rate": percent(post_pass, len(paired)),
            "gain": percent(post_pass - pre_pass, len(paired)),
            "improved": sum(row["pre"] == "Chưa đạt" and row["post"] == "Đạt" for row in paired),
            "declined": sum(row["pre"] == "Đạt" and row["post"] == "Chưa đạt" for row in paired),
            "practice_traced": len({
                (event["participant"], event["skill_code"], event["problem_id"]) for event in events
                if event["group"] == group and event["phase"] == PHASES["practice"]
            }),
            "episodes": len(errors), "hinted": len(hinted), "repaired_hinted": len(repaired),
            "hinted_rate": percent(len(repaired), len(hinted)),
            "median_attempts": median(episode["attempts_to_repair"] for episode in repaired) if repaired else None,
            "unfinished_hinted": sum(episode["outcome"] == "Còn đang sửa" for episode in hinted),
            "skipped_hinted": sum(episode["outcome"] == "Đã bỏ qua" for episode in hinted),
            "ai_rate": percent(group_row["ai"], group_row["ai"] + group_row["fallback"]),
        })
        for label in sorted({episode["exposure"] for episode in errors}):
            selected = [episode for episode in errors if episode["exposure"] == label]
            exposure.append({
                "group": group, "exposure": label, "episodes": len(selected),
                "repaired": sum(episode["outcome"] == "Đã sửa đúng" for episode in selected),
                "unfinished": sum(episode["outcome"] == "Còn đang sửa" for episode in selected),
                "skipped": sum(episode["outcome"] == "Đã bỏ qua" for episode in selected),
            })
    return comparison, exposure, episodes
