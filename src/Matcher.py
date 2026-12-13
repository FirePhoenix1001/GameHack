# -*- coding: utf-8 -*-
"""
Matcher.py - 高精度圖形比對與特徵匹配引擎
支援 SIFT 特徵匹配 + RANSAC 同態變換定位，ORB 特徵匹配，以及多尺度模板匹配備援。
相容 OpenCV 4.x / 5.x。
"""

import cv2
import numpy as np
from dataclasses import dataclass
from typing import Optional, List, Tuple


@dataclass
class MatchResult:
    success: bool
    center_x: float = 0.0          # 在圖庫內的相對 X 座標 (像素)
    center_y: float = 0.0          # 在圖庫內的相對 Y 座標 (像素)
    confidence: float = 0.0        # 信心度 (0.0 ~ 1.0)
    inliers_count: int = 0         # 特徵點內點數量
    algorithm: str = "None"        # 使用的演算法名稱
    bbox: Optional[List[Tuple[float, float]]] = None  # 邊界框 4 個頂點座標
    debug_image: Optional[np.ndarray] = None          # 標註可視化偵錯圖
    message: str = ""              # 詳細說明或錯誤訊息


class ImageMatcher:
    """影像匹配辨識器"""

    def __init__(self, min_inliers: int = 6, confidence_threshold: float = 0.45):
        self.min_inliers = min_inliers
        self.confidence_threshold = confidence_threshold

        # 初始化 SIFT 提取器
        self.sift = cv2.SIFT_create(
            nfeatures=2000,
            contrastThreshold=0.03,
            edgeThreshold=10,
            sigma=1.6
        )

        # 初始化 FLANN 匹配器
        FLANN_INDEX_KDTREE = 1
        index_params = dict(algorithm=FLANN_INDEX_KDTREE, trees=5)
        search_params = dict(checks=50)
        self.flann = cv2.FlannBasedMatcher(index_params, search_params)

        # 初始化 ORB 提取器與漢明距離匹配器
        self.orb = cv2.ORB_create(nfeatures=2000)
        self.bf_hamming = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)

    def match(self, gallery_img: np.ndarray, sample_img: np.ndarray) -> MatchResult:
        """
        在圖庫 (gallery_img) 中尋找範例 (sample_img) 的位置
        """
        if gallery_img is None or sample_img is None:
            return MatchResult(success=False, message="輸入影像為空")

        if gallery_img.size == 0 or sample_img.size == 0:
            return MatchResult(success=False, message="影像尺寸為 0")

        # 1. 優先使用 SIFT 特徵點與同態匹配
        sift_result = self._match_sift(gallery_img, sample_img)
        if sift_result.success:
            return sift_result

        # 2. 備援嘗試 ORB 特徵點比對
        orb_result = self._match_orb(gallery_img, sample_img)
        if orb_result.success:
            return orb_result

        # 3. 備援嘗試多尺度模板匹配
        template_result = self._match_multiscale_template(gallery_img, sample_img)
        if template_result.success:
            return template_result

        # 比對失敗，生成失敗診斷圖
        debug_img = self._create_failure_debug_image(gallery_img, sample_img, "未找到符合的目標")
        return MatchResult(
            success=False,
            algorithm="None",
            debug_image=debug_img,
            message="未能在圖庫中定位出範例圖案 (特徵點與模板比對皆未達標)"
        )

    def _match_sift(self, gallery_img: np.ndarray, sample_img: np.ndarray) -> MatchResult:
        try:
            kp_sample, des_sample = self.sift.detectAndCompute(sample_img, None)
            kp_gallery, des_gallery = self.sift.detectAndCompute(gallery_img, None)

            if des_sample is None or des_gallery is None or len(kp_sample) < 4 or len(kp_gallery) < 4:
                return MatchResult(success=False, algorithm="SIFT", message="SIFT 特徵點數量不足")

            matches = self.flann.knnMatch(des_sample, des_gallery, k=2)

            good_matches = []
            for pair in matches:
                if len(pair) == 2:
                    m, n = pair
                    if m.distance < 0.75 * n.distance:
                        good_matches.append(m)

            if len(good_matches) < self.min_inliers:
                return MatchResult(
                    success=False,
                    algorithm="SIFT",
                    inliers_count=len(good_matches),
                    message=f"SIFT 良好匹配點僅 {len(good_matches)} 個 (門檻 {self.min_inliers})"
                )

            src_pts = np.float32([kp_sample[m.queryIdx].pt for m in good_matches]).reshape(-1, 1, 2)
            dst_pts = np.float32([kp_gallery[m.trainIdx].pt for m in good_matches]).reshape(-1, 1, 2)

            M, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
            if M is None or mask is None:
                return MatchResult(success=False, algorithm="SIFT", message="Homography 計算失敗")

            matches_mask = mask.ravel().tolist()
            inliers_count = matches_mask.count(1)

            if inliers_count < self.min_inliers:
                return MatchResult(
                    success=False,
                    algorithm="SIFT",
                    inliers_count=inliers_count,
                    message=f"RANSAC 內點數不足 ({inliers_count}/{self.min_inliers})"
                )

            h, w = sample_img.shape[:2]
            pts = np.float32([[0, 0], [0, h - 1], [w - 1, h - 1], [w - 1, 0]]).reshape(-1, 1, 2)
            dst_corners = cv2.perspectiveTransform(pts, M)

            cx, cy = self._target_center(M, mask, dst_pts, sample_img, gallery_img, dst_corners)

            confidence = min(1.0, 0.5 + (inliers_count / 40.0))

            bbox_coords = [(float(pt[0][0]), float(pt[0][1])) for pt in dst_corners]
            debug_img = self._create_feature_debug_image(
                sample_img, gallery_img, kp_sample, kp_gallery, good_matches, matches_mask,
                cx, cy, dst_corners, f"SIFT (Inliers: {inliers_count})"
            )

            return MatchResult(
                success=True,
                center_x=cx,
                center_y=cy,
                confidence=confidence,
                inliers_count=inliers_count,
                algorithm="SIFT",
                bbox=bbox_coords,
                debug_image=debug_img,
                message=f"SIFT 匹配成功！匹配點: {inliers_count} 個，目標座標: ({cx:.1f}, {cy:.1f})"
            )

        except Exception as e:
            return MatchResult(success=False, algorithm="SIFT", message=f"SIFT 異常: {e}")

    def _match_orb(self, gallery_img: np.ndarray, sample_img: np.ndarray) -> MatchResult:
        try:
            kp_sample, des_sample = self.orb.detectAndCompute(sample_img, None)
            kp_gallery, des_gallery = self.orb.detectAndCompute(gallery_img, None)

            if des_sample is None or des_gallery is None or len(kp_sample) < 4 or len(kp_gallery) < 4:
                return MatchResult(success=False, algorithm="ORB", message="ORB 特徵點不足")

            matches = self.bf_hamming.knnMatch(des_sample, des_gallery, k=2)

            good_matches = []
            for pair in matches:
                if len(pair) == 2:
                    m, n = pair
                    if m.distance < 0.75 * n.distance:
                        good_matches.append(m)

            if len(good_matches) < self.min_inliers:
                return MatchResult(success=False, algorithm="ORB", message="ORB 良好匹配點不足")

            src_pts = np.float32([kp_sample[m.queryIdx].pt for m in good_matches]).reshape(-1, 1, 2)
            dst_pts = np.float32([kp_gallery[m.trainIdx].pt for m in good_matches]).reshape(-1, 1, 2)

            M, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
            if M is None or mask is None:
                return MatchResult(success=False, algorithm="ORB", message="ORB Homography 失敗")

            matches_mask = mask.ravel().tolist()
            inliers_count = matches_mask.count(1)

            if inliers_count < self.min_inliers:
                return MatchResult(success=False, algorithm="ORB", message="ORB 內點不足")

            h, w = sample_img.shape[:2]
            pts = np.float32([[0, 0], [0, h - 1], [w - 1, h - 1], [w - 1, 0]]).reshape(-1, 1, 2)
            dst_corners = cv2.perspectiveTransform(pts, M)

            cx, cy = self._target_center(M, mask, dst_pts, sample_img, gallery_img, dst_corners)

            confidence = min(1.0, 0.5 + (inliers_count / 30.0))
            bbox_coords = [(float(pt[0][0]), float(pt[0][1])) for pt in dst_corners]
            debug_img = self._create_feature_debug_image(
                sample_img, gallery_img, kp_sample, kp_gallery, good_matches, matches_mask,
                cx, cy, dst_corners, f"ORB (Inliers: {inliers_count})"
            )

            return MatchResult(
                success=True,
                center_x=cx,
                center_y=cy,
                confidence=confidence,
                inliers_count=inliers_count,
                algorithm="ORB",
                bbox=bbox_coords,
                debug_image=debug_img,
                message=f"ORB 匹配成功！匹配點: {inliers_count} 個，目標座標: ({cx:.1f}, {cy:.1f})"
            )
        except Exception as e:
            return MatchResult(success=False, algorithm="ORB", message=f"ORB 異常: {e}")

    def _match_multiscale_template(self, gallery_img: np.ndarray, sample_img: np.ndarray) -> MatchResult:
        try:
            gh, gw = gallery_img.shape[:2]
            sh, sw = sample_img.shape[:2]

            templates = [("Full", sample_img)]
            if sh > 30 and sw > 30:
                crop = sample_img[int(sh * 0.12):int(sh * 0.88), int(sw * 0.12):int(sw * 0.88)]
                templates.append(("CroppedCenter", crop))

            best_val = -1.0
            best_loc = None
            best_scale = 1.0
            best_w = 0
            best_h = 0

            scales = np.linspace(0.5, 1.5, 21)

            for mode, tpl in templates:
                th, tw = tpl.shape[:2]
                for scale in scales:
                    target_w = int(tw * scale)
                    target_h = int(th * scale)

                    if target_w <= 10 or target_h <= 10 or target_w >= gw or target_h >= gh:
                        continue

                    resized_tpl = cv2.resize(
                        tpl, (target_w, target_h),
                        interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
                    )
                    res = cv2.matchTemplate(gallery_img, resized_tpl, cv2.TM_CCOEFF_NORMED)
                    min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(res)

                    if max_val > best_val:
                        best_val = max_val
                        best_loc = max_loc
                        best_scale = scale
                        best_w = target_w
                        best_h = target_h

            if best_val >= self.confidence_threshold and best_loc is not None:
                cx = float(best_loc[0] + best_w / 2.0)
                cy = float(best_loc[1] + best_h / 2.0)

                x1, y1 = best_loc[0], best_loc[1]
                x2, y2 = x1 + best_w, y1 + best_h
                bbox = [(float(x1), float(y1)), (float(x1), float(y2)), (float(x2), float(y2)), (float(x2), float(y1))]

                debug_img = self._create_template_debug_image(
                    sample_img, gallery_img, cx, cy, (x1, y1, best_w, best_h), best_val, best_scale
                )

                return MatchResult(
                    success=True,
                    center_x=cx,
                    center_y=cy,
                    confidence=float(best_val),
                    inliers_count=0,
                    algorithm="TemplateMatch",
                    bbox=bbox,
                    debug_image=debug_img,
                    message=f"模板匹配成功！相似度: {best_val:.2f} (縮放 {best_scale:.2f}x)，座標: ({cx:.1f}, {cy:.1f})"
                )

            return MatchResult(
                success=False,
                algorithm="TemplateMatch",
                confidence=float(max(0.0, best_val)),
                message=f"模板比對最高相似度僅 {best_val:.2f} (低於門檻 {self.confidence_threshold:.2f})"
            )

        except Exception as e:
            return MatchResult(success=False, algorithm="TemplateMatch", message=f"模板匹配異常: {e}")

    @staticmethod
    def _target_center(M, mask, dst_pts, sample_img, gallery_img, dst_corners) -> Tuple[float, float]:
        """
        目標中心點：優先用 Homography 把範例圖的正中心投影到圖庫上（特徵點集中在一側時也不會偏）；
        若投影結果不合理（四角不是凸四邊形或中心落在圖庫外），退回用內點平均位置。
        """
        gh, gw = gallery_img.shape[:2]
        h, w = sample_img.shape[:2]
        center = cv2.perspectiveTransform(np.float32([[[w / 2.0, h / 2.0]]]), M)[0][0]
        cx, cy = float(center[0]), float(center[1])
        convex = cv2.isContourConvex(np.int32(dst_corners))
        if not convex or not (0 <= cx < gw and 0 <= cy < gh):
            inliers = dst_pts[mask.ravel() == 1]
            cx = float(np.mean(inliers[:, 0, 0]))
            cy = float(np.mean(inliers[:, 0, 1]))
        cx = max(0.0, min(float(gw - 1), cx))
        cy = max(0.0, min(float(gh - 1), cy))
        return cx, cy

    def _create_feature_debug_image(
        self,
        sample_img: np.ndarray,
        gallery_img: np.ndarray,
        kp_sample,
        kp_gallery,
        matches,
        matches_mask,
        cx: float,
        cy: float,
        dst_corners,
        title: str
    ) -> np.ndarray:
        draw_params = dict(
            matchColor=(0, 255, 0),
            singlePointColor=(255, 0, 0),
            matchesMask=matches_mask,
            flags=cv2.DrawMatchesFlags_NOT_DRAW_SINGLE_POINTS
        )

        match_img = cv2.drawMatches(
            sample_img, kp_sample, gallery_img, kp_gallery, matches, None, **draw_params
        )

        offset_x = sample_img.shape[1]

        try:
            poly_pts = dst_corners.copy()
            poly_pts[:, 0, 0] += offset_x
            cv2.polylines(match_img, [np.int32(poly_pts)], True, (0, 0, 255), 3, cv2.LINE_AA)
        except Exception:
            pass

        draw_cx = int(cx + offset_x)
        draw_cy = int(cy)
        cv2.circle(match_img, (draw_cx, draw_cy), 8, (0, 255, 255), -1, cv2.LINE_AA)
        cv2.circle(match_img, (draw_cx, draw_cy), 14, (0, 0, 255), 2, cv2.LINE_AA)
        cv2.line(match_img, (draw_cx - 20, draw_cy), (draw_cx + 20, draw_cy), (0, 255, 255), 2, cv2.LINE_AA)
        cv2.line(match_img, (draw_cx, draw_cy - 20), (draw_cx, draw_cy + 20), (0, 255, 255), 2, cv2.LINE_AA)

        cv2.putText(
            match_img, f"{title} Target: ({cx:.0f}, {cy:.0f})",
            (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2, cv2.LINE_AA
        )

        return match_img

    def _create_template_debug_image(
        self,
        sample_img: np.ndarray,
        gallery_img: np.ndarray,
        cx: float,
        cy: float,
        rect: Tuple[int, int, int, int],
        score: float,
        scale: float
    ) -> np.ndarray:
        sh, sw = sample_img.shape[:2]
        gh, gw = gallery_img.shape[:2]

        max_h = max(sh, gh)
        canvas = np.zeros((max_h, sw + gw + 10, 3), dtype=np.uint8)

        canvas[:sh, :sw] = sample_img
        canvas[:gh, sw + 10:sw + 10 + gw] = gallery_img.copy()

        x, y, w, h = rect
        draw_x = sw + 10 + x
        draw_y = y
        cv2.rectangle(canvas, (draw_x, draw_y), (draw_x + w, draw_y + h), (0, 255, 0), 3)

        draw_cx = int(sw + 10 + cx)
        draw_cy = int(cy)
        cv2.circle(canvas, (draw_cx, draw_cy), 8, (0, 255, 255), -1)
        cv2.line(canvas, (draw_cx - 15, draw_cy), (draw_cx + 15, draw_cy), (0, 255, 255), 2)
        cv2.line(canvas, (draw_cx, draw_cy - 15), (draw_cx, draw_cy + 15), (0, 255, 255), 2)

        cv2.putText(
            canvas, f"Template Match (Score: {score:.2f}, Scale: {scale:.2f}x)",
            (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2, cv2.LINE_AA
        )

        return canvas

    def _create_failure_debug_image(
        self,
        gallery_img: np.ndarray,
        sample_img: np.ndarray,
        reason: str
    ) -> np.ndarray:
        sh, sw = sample_img.shape[:2]
        gh, gw = gallery_img.shape[:2]

        max_h = max(sh, gh, 100)
        canvas = np.zeros((max_h, sw + gw + 10, 3), dtype=np.uint8)

        canvas[:sh, :sw] = sample_img
        canvas[:gh, sw + 10:sw + 10 + gw] = gallery_img

        cv2.putText(
            canvas, f"MATCH FAILED: {reason}",
            (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2, cv2.LINE_AA
        )

        return canvas
