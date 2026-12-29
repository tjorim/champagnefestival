package be.champagnefestival.android.data.model

import kotlinx.serialization.Serializable

@Serializable
data class OrderItem(
    val product_id: String,
    val name: String,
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
data class CheckInOut(val registration: CheckInGuestOut, val already_checked_in: Boolean)

/** Units still to be handed over for this order line. */
val OrderItem.pendingQuantity: Int
    get() = (quantity - delivered_quantity).coerceAtLeast(0)
