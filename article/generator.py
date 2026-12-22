import re
import time

from main_system.quality_checker import quality_check
from main_system.rewrite import rewrite_article

from utils.gemini_client import call_gemini
from utils.evaluation_parser import parse_evaluation
from utils.logger import (
    log_info,
    log_warning,
)

from main_system.config import (
    EVALUATION_RETRY_WAIT,
    GEMINI_RETRY_WAIT,
    GEMINI_MODEL_ARTICLE,
)

from user_config import (
    MIN_SCORE,
    MIN_SEO_SCORE,
    MAX_REWRITE,
    MAX_RETRY,
    ARTICLE_MIN_LENGTH,
    ARTICLE_MAX_LENGTH,
)


def extract_title(article):
    """記事本文から「タイトル：」のタイトルを抽出する。"""
    match = re.search(
        r"^タイトル[:：]\s*(.+)$",
        article,
        re.MULTILINE,
    )

    if not match:
        raise ValueError("記事内にタイトルが見つかりません。")

    return match.group(1).strip()


def remove_before_title(article):
    """「タイトル：」より前にある余計な文章を削除する。"""
    title_match = re.search(
        r"^タイトル[:：]",
        article,
        re.MULTILINE,
    )

    if not title_match:
        raise ValueError("記事内にタイトルが見つかりません。")

    return article[title_match.start():].strip()


def evaluate_article(
    client,
    article,
    theme,
    angle,
    past_articles_text,
    knowledge,
):
    """記事を評価し、評価原文と解析済み評価を返す。"""
    last_error = None

    for attempt in range(MAX_RETRY):
        evaluation = quality_check(
            client,
            article,
            theme,
            angle,
            knowledge,
            past_articles_text,
        )

        parsed = parse_evaluation(evaluation)

        if parsed["score"] > 0 and parsed["seo_score"] > 0:
            return evaluation, parsed

        last_error = ValueError(
            "品質評価の形式が不正です。SCOREまたはSEOを取得できません。"
        )
        log_warning(
            f"品質評価の形式を再確認します ({attempt + 1}/{MAX_RETRY})。"
        )

        if attempt < MAX_RETRY - 1:
            time.sleep(EVALUATION_RETRY_WAIT)

    raise last_error or RuntimeError("記事の品質評価に失敗しました。")


def _generate_initial_article(client, prompt):
    """記事を生成し、タイトルと文字数を検証する。"""
    last_error = None

    for attempt in range(MAX_RETRY):
        response = call_gemini(
            client=client,
            model=GEMINI_MODEL_ARTICLE,
            contents=prompt,
        )

        try:
            article = remove_before_title(response.text.strip())
            extract_title(article)

            article_length = len(article)
            if ARTICLE_MIN_LENGTH <= article_length <= ARTICLE_MAX_LENGTH:
                return article

            raise ValueError(
                f"記事の文字数が範囲外です: {article_length}文字 "
                f"(許容範囲 {ARTICLE_MIN_LENGTH}〜{ARTICLE_MAX_LENGTH}文字)"
            )

        except ValueError as exc:
            last_error = exc
            log_warning(
                f"記事生成結果を再生成します ({attempt + 1}/{MAX_RETRY}): {exc}"
            )
            if attempt < MAX_RETRY - 1:
                time.sleep(GEMINI_RETRY_WAIT)

    raise RuntimeError(
        f"記事を規定の形式・文字数で生成できませんでした: {last_error}"
    )


def _evaluation_passed(parsed):
    return (
        parsed["score"] >= MIN_SCORE
        and parsed["seo_score"] >= MIN_SEO_SCORE
        and parsed["duplicate"] == "OK"
        and parsed["latest"] == "OK"
        and not parsed["improvements"]
    )


def generate_article(
    client,
    prompt,
    knowledge,
    past_articles_text,
    theme,
    angle,
):
    """記事生成、品質評価、必要なリライトを行う。"""
    article = _generate_initial_article(client, prompt)
    evaluation = ""
    parsed = None

    for rewrite_count in range(MAX_REWRITE + 1):
        evaluation, parsed = evaluate_article(
            client=client,
            article=article,
            theme=theme,
            angle=angle,
            past_articles_text=past_articles_text,
            knowledge=knowledge,
        )

        log_info(
            f"品質評価: SCORE={parsed['score']} / SEO={parsed['seo_score']} / "
            f"DUPLICATE={parsed['duplicate']} / LATEST={parsed['latest']}"
        )

        if _evaluation_passed(parsed):
            log_info("品質・SEO・重複・最新情報の基準をすべて満たしました。")
            return {
                "article": article,
                "evaluation": evaluation,
                "score": parsed["score"],
                "seo_score": parsed["seo_score"],
                "duplicate_result": parsed["duplicate"],
                "latest_result": parsed["latest"],
            }

        if rewrite_count >= MAX_REWRITE:
            break

        improvements = parsed["improvements"].strip()
        if not improvements:
            reasons = []
            if parsed["score"] < MIN_SCORE:
                reasons.append(
                    f"品質スコアを{MIN_SCORE}点以上に改善する（現在{parsed['score']}点）"
                )
            if parsed["seo_score"] < MIN_SEO_SCORE:
                reasons.append(
                    f"SEOスコアを{MIN_SEO_SCORE}点以上に改善する（現在{parsed['seo_score']}点）"
                )
            if parsed["duplicate"] != "OK":
                reasons.append("過去記事との重複を解消する")
            if parsed["latest"] != "OK":
                reasons.append("AIサービス情報の不確かな記述を修正する")
            improvements = "\n".join(f"・{item}" for item in reasons)

        log_info(
            f"記事をリライトします ({rewrite_count + 1}/{MAX_REWRITE})。"
        )

        rewritten = rewrite_article(
            client=client,
            article=article,
            knowledge=knowledge,
            improvements=improvements,
        )

        article = remove_before_title(rewritten.strip())
        extract_title(article)

        if not (ARTICLE_MIN_LENGTH <= len(article) <= ARTICLE_MAX_LENGTH):
            raise RuntimeError(
                "リライト後の記事が文字数範囲外です: "
                f"{len(article)}文字 "
                f"(許容範囲 {ARTICLE_MIN_LENGTH}〜{ARTICLE_MAX_LENGTH}文字)"
            )

    raise RuntimeError(
        "記事が品質基準を満たしませんでした。"
        f" 最終評価: SCORE={parsed['score']}, SEO={parsed['seo_score']}, "
        f"DUPLICATE={parsed['duplicate']}, LATEST={parsed['latest']}。"
        f" リライト回数: 最大{MAX_REWRITE}回。"
    )
