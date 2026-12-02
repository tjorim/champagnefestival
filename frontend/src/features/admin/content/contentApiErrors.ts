import { registerApiErrorMessages } from "@/lib/api/apiErrors";
import { m } from "@/paraglide/messages";

// The error codes of the managed content screens (text pages, news, press kit, photo albums). Only
// those lazy screens show them, so they register here instead of sitting in the landing page's entry
// chunk (#1808). Every screen that can show one imports this module for its side effect.
registerApiErrorMessages({
  content_page_body_required: m.api_error_content_page_body_required,
  content_page_title_required: m.api_error_content_page_title_required,
  content_page_not_found: m.api_error_content_page_not_found,
  news_item_not_found: m.api_error_news_item_not_found,
  news_image_invalid: m.api_error_news_image_invalid,
  news_image_unsupported_type: m.api_error_news_image_unsupported_type,
  news_image_too_large: m.api_error_news_image_too_large,
  news_image_shape: m.api_error_news_image_shape,
  press_kit_item_not_found: m.api_error_press_kit_item_not_found,
  press_kit_file_required: m.api_error_press_kit_file_required,
  press_kit_file_invalid: m.api_error_press_kit_file_invalid,
  press_kit_file_unsupported_type: m.api_error_press_kit_file_unsupported_type,
  press_kit_file_too_large: m.api_error_press_kit_file_too_large,
  press_kit_order_stale: m.api_error_press_kit_order_stale,
  photo_album_not_found: m.api_error_photo_album_not_found,
  album_photo_not_found: m.api_error_album_photo_not_found,
  photo_unsupported_type: m.api_error_photo_unsupported_type,
  photo_too_large: m.api_error_photo_too_large,
  photo_invalid: m.api_error_photo_invalid,
  photo_edition_budget_exceeded: m.api_error_photo_edition_budget_exceeded,
  photo_album_empty: m.api_error_photo_album_empty,
  photo_order_stale: m.api_error_photo_order_stale,
  edition_not_found: m.api_error_edition_not_found,
});
