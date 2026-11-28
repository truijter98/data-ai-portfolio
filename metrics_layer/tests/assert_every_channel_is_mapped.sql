select touch_id, channel
from {{ ref('stg_marketing__touches') }}
where channel = 'Unmapped'
