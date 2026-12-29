package be.champagnefestival.android.data.model

import kotlinx.serialization.Serializable

@Serializable
data class OrderItem(
    val product_id: String,
    val name: String,
    val name_nl: String? = null,
    val name_fr: String? = null,
    val name_en: String? = null,
    val quantity: Int,
    val price: Double,
    val category: String,
    val delivered_quantity: Int = 0,
    val delivered: Boolean = false
)

@Serializable
data class CheckInGuestOut(
    val id: String,
    val name: String,
    val event_id: String,
    val event_title: String,
    val table_id: String? = null,
    val table_name: String? = null,
    val guest_count: Int,
    val order_items: List<OrderItem> = emptyList(),
    val notes: String = "",
    val status: String,
    val checked_in: Boolean,
    val checked_in_at: String? = null,
    val strap_issued: Boolean
)

@Serializable
data class CheckInLookupRequest(val token: String)

@Serializable
data class CheckInRequest(val token: String, val issue_strap: Boolean = true)

@Serializable
data class VolunteerCheckInRequest(val issue_strap: Boolean = true)

/** Absolute delivered count for one order line. */
@Serializable
data class DeliveryUpdate(val product_id: String, val delivered_quantity: Int)

/** Fields left null are not sent, so the server keeps their value. */
@Serializable
data class VolunteerRegistrationUpdate(val order_items: List<DeliveryUpdate>? = null, val strap_issued: Boolean? = null)

@Serializable
data class CheckInOut(
    val registration: CheckInGuestOut,
    val already_checked_in: Boolean,
    val stamp_progress: StampProgress? = null
)

/** The guest's loyalty card after this check-in. */
@Serializable
data class StampProgress(val stamps: Int, val box_count: Int, val reward_earned: Boolean)

@Serializable
data class TableOrders(val table_id: String, val table_name: String, val registrations: List<CheckInGuestOut>)

/** Units still to be handed over for this order line. */
val OrderItem.pendingQuantity: Int
    get() = (quantity - delivered_quantity).coerceAtLeast(0)

val CheckInGuestOut.pendingItems: Int
    get() = order_items.sumOf { it.pendingQuantity }

val CheckInGuestOut.isCancelled: Boolean
    get() = status == "cancelled"

/** The product name in the language of the device, or in Dutch when it has no translation. */
fun OrderItem.localizedName(language: String): String = when (language) {
    "fr" -> name_fr
    "en" -> name_en
    else -> name_nl
}?.takeIf { it.isNotBlank() } ?: name
