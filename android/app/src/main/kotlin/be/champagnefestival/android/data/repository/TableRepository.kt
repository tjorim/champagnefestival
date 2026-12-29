package be.champagnefestival.android.data.repository

import be.champagnefestival.android.data.api.ChampagneApiService
import be.champagnefestival.android.data.model.TableOrders
import be.champagnefestival.android.data.model.VenuePlan
import retrofit2.HttpException

interface TableRepository {
    suspend fun getVenuePlan(editionId: String, authToken: String): Result<VenuePlan>

    suspend fun getTableOrders(tableId: String, authToken: String): Result<TableOrders>
}

class DefaultTableRepository(private val apiService: ChampagneApiService) : TableRepository {
    override suspend fun getVenuePlan(editionId: String, authToken: String): Result<VenuePlan> =
        runApiCall(mapHttpException = ::mapVolunteerException) {
            apiService.getVenuePlan(auth = bearer(authToken), editionId = editionId)
        }

    override suspend fun getTableOrders(tableId: String, authToken: String): Result<TableOrders> =
        runApiCall(mapHttpException = ::mapTableException) {
            apiService.getTableOrders(auth = bearer(authToken), tableId = tableId)
        }

    private fun mapTableException(exception: HttpException): Exception = if (exception.code() == 404) {
        ApiException(exception.message(), ApiErrorReason.TABLE_NOT_FOUND, exception)
    } else {
        mapVolunteerException(exception)
    }
}
