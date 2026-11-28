select
    touches.touch_id,
    touches.account_id,
    touches.touched_at,
    coalesce(mapping.channel, 'Unmapped') as channel
from {{ source('raw', 'marketing_touches') }} as touches
left join {{ ref('channel_mapping') }} as mapping
    on lower(trim(touches.channel_raw)) = lower(trim(mapping.channel_raw))
