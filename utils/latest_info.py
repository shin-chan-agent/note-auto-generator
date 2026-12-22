from datetime import datetime
from zoneinfo import ZoneInfo

from utils.logger import (
    log_info,
    log_error,
)

from main_system.config import GEMINI_MODEL_LATEST

from utils.gemini_client import (
    call_gemini,
    GeminiDailyQuotaExceeded,
    GeminiServiceUnavailableCircuitOpen,
)

from utils.json_parser import parse_json

from utils.knowledge_manager import (
    merge_service,
    needs_update,
    needs_retry,
    mark_update_failed,
    get_service,
)


def create_prompt(service_name):
    """
    サービス名から公式情報を検索するためのプロンプト。
    """

    return f"""
あなたはAIサービスに関する知識を整理するアシスタントです。

「{service_name}」について、あなたが学習済みの知識から把握している情報を整理してください。
この処理ではWeb検索・Google Search grounding・外部サイトへのアクセスは行いません。
したがって、現在の提供状況や料金をリアルタイムに確認できたかのように表現してはいけません。

【最重要ルール】

・確実性の低いモデル名、料金、機能、制限事項は追加しないでください。
・URLを推測して作成しないでください。
・公式情報を実際に確認したと主張しないでください。
・根拠を確認できない情報は、無理に項目を埋めず空のリストにしてください。
・sourcesは必ず空のリストにしてください。
・last_verifiedは空文字にしてください。実際の外部確認を行っていないためです。

【取得対象】

・利用可能なモデル
　無料・有料を問わず主要モデルを列挙してください。
　API専用モデルも含めてください。

・料金プラン
・API料金
・主要機能
・制限事項
・注意事項

【情報の条件】

・現在提供中の情報を取得してください。
・公開予定、提供予定、開発予定の情報は含めないでください。
・非推奨だが利用可能なものは "deprecated"
・提供終了・新規利用不可のものは "discontinued"
・現在利用可能なものは "available"

statusを確実に判断できない項目は、推測で追加せず省略してください。

【出力】

JSONのみ返してください。
Markdown、コードブロック、説明、コメントは禁止です。

以下の構造を厳密に守ってください。

{{
  "name": "",
  "status": "available",
  "last_verified": "",
  "updated_at": "",
  "sources": [],
  "models": [
    {{
      "id": "",
      "name": "",
      "aliases": [],
      "status": "available",
      "effective_date": "",
      "last_updated": "",
      "description": "",
      "modalities": [],
      "api_available": true
    }}
  ],
  "plans": [
    {{
      "id": "",
      "name": "",
      "aliases": [],
      "status": "available",
      "effective_date": "",
      "last_updated": "",
      "billing": "",
      "description": "",
      "pricing": [
        {{
          "name": "",
          "unit": "",
          "price": "",
          "currency": ""
        }}
      ]
    }}
  ],
  "features": [
    {{
      "id": "",
      "name": "",
      "aliases": [],
      "status": "available",
      "effective_date": "",
      "last_updated": "",
      "description": "",
      "category": ""
    }}
  ],
  "limitations": [
    {{
      "id": "",
      "name": "",
      "status": "available",
      "last_updated": "",
      "description": "",
      "category": ""
    }}
  ],
  "notes": [
    {{
      "id": "",
      "title": "",
      "category": "",
      "status": "available",
      "description": "",
      "last_updated": ""
    }}
  ]
}}
"""


def validate_service_data(
    service_data,
    service_id,
):
    if not isinstance(
        service_data,
        dict,
    ):
        log_error(
            f"最新情報JSONがdictではありません: {service_id}"
        )
        return False

    required_fields = [
        "name",
        "models",
        "plans",
        "features",
        "limitations",
        "notes",
    ]

    for field in required_fields:

        if field not in service_data:
            log_error(
                f"最新情報JSONに必須項目がありません: "
                f"{service_id} / {field}"
            )
            return False

    for field in [
        "models",
        "plans",
        "features",
        "limitations",
        "notes",
    ]:

        if not isinstance(
            service_data[field],
            list,
        ):
            log_error(
                f"最新情報JSONの{field}が"
                f"リストではありません: {service_id}"
            )
            return False

    if not isinstance(
        service_data.get("sources", []),
        list,
    ):
        log_error(
            f"最新情報JSONのsourcesが"
            f"リストではありません: {service_id}"
        )
        return False

    return True


def fetch_service_info(
    client,
    service_id,
):
    """
    サービス名を使い、モデルの学習済み知識を整理する。
    """

    prompt = create_prompt(service_id)

    response = call_gemini(
        client,
        model=GEMINI_MODEL_LATEST,
        contents=prompt,
    )

    if not response.text:
        raise Exception(
            f"Gemini response is empty: {service_id}"
        )

    with open(
        "gemini_response.txt",
        "w",
        encoding="utf-8",
    ) as f:
        f.write(response.text)

    try:
        service_data = parse_json(
            response.text
        )

    except Exception as e:
        log_error(
            f"JSON解析失敗: {service_id}"
        )
        log_error(str(e))
        return None

    if not validate_service_data(
        service_data,
        service_id,
    ):
        return None

    # サービス名を設定
    service_data["name"] = (
        service_data.get("name")
        or service_id
    )

    # sources 最大5件
    service_data["sources"] = (
        service_data.get(
            "sources",
            [],
        )[:5]
    )

    # description 最大200文字
    for section in [
        "models",
        "features",
        "limitations",
        "notes",
    ]:
        for item in service_data.get(
            section,
            [],
        ):
            description = item.get(
                "description"
            )

            if isinstance(
                description,
                str,
            ):
                item["description"] = (
                    description[:200]
                )

    # aliases 最大3件
    for section in [
        "models",
        "plans",
        "features",
    ]:
        for item in service_data.get(
            section,
            [],
        ):
            aliases = item.get(
                "aliases"
            )

            if isinstance(
                aliases,
                list,
            ):
                item["aliases"] = aliases[:3]

    now = datetime.now(
        ZoneInfo("Asia/Tokyo")
    ).date().isoformat()

    service_data["updated_at"] = now

    # groundingを使用しないため、今回の更新を外部情報の検証済みとは扱わない。
    # 既存のlast_verifiedは保持し、新規サービスでは未設定のままにする。
    previous_service = get_service(service_id)
    previous_verified = (
        previous_service.get("last_verified")
        if isinstance(previous_service, dict)
        else None
    )
    if previous_verified:
        service_data["last_verified"] = previous_verified
    else:
        service_data.pop("last_verified", None)

    # 外部ソースを確認していないため、生成モデルが返したURLは保存しない。
    service_data["sources"] = []
    service_data["verification_status"] = "model_knowledge_only"
    service_data["verification_mode"] = "model_knowledge_only"
    service_data["update_failed"] = False

    log_info(
        f"取得サービス: {service_id}"
    )

    return service_data


def fetch_latest_info(
    client,
    services,
):
    """
    指定サービスに関する学習済み知識を整理し、
    AI知識DBへ反映する。
    """

    for service_id in services:

        if (
            not needs_update(service_id)
            and not needs_retry(service_id)
        ):
            log_info(
                f"{service_id} は更新不要のためスキップ"
            )
            continue

        log_info(
            f"{service_id} に関する知識を整理します"
        )

        try:
            service_data = fetch_service_info(
                client,
                service_id,
            )

        except GeminiServiceUnavailableCircuitOpen:
            # 503サーキットブレーカーはmainまで伝播させ、以降の全処理を止める。
            raise

        except GeminiDailyQuotaExceeded as e:
            log_error(
                f"{service_id} の最新情報取得で日次クォータ超過: {e}"
            )
            mark_update_failed(service_id)
            # 同じ日次上限で残りのサービスを連続呼び出ししない。
            break

        except Exception as e:
            log_error(
                f"{service_id} の最新情報取得失敗"
            )
            log_error(str(e))
            mark_update_failed(service_id)
            continue

        if service_data is None:

            mark_update_failed(
                service_id
            )
            continue

        merge_service(
            service_id,
            service_data,
        )

        log_info(
            f"{service_id} のAI知識DBへの反映が完了しました"
        )