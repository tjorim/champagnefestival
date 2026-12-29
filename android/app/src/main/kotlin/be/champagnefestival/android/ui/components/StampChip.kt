package be.champagnefestival.android.ui.components

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CardGiftcard
import androidx.compose.material.icons.filled.Verified
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import be.champagnefestival.android.R
import be.champagnefestival.android.data.model.StampProgress

/** The guest's loyalty card. An earned reward stands out, because staff have to hand it over. */
@Composable
fun StampChip(progress: StampProgress, modifier: Modifier = Modifier) {
    if (progress.reward_earned) {
        StatusChip(
            stringResource(R.string.stamp_reward_earned),
            StatusTone.WARNING,
            modifier,
            Icons.Default.CardGiftcard
        )
    } else {
        StatusChip(
            stringResource(R.string.stamp_progress_format, progress.stamps, progress.box_count),
            StatusTone.NEUTRAL,
            modifier,
            Icons.Default.Verified
        )
    }
}
