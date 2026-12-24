"""Producer event order, independent of wall-clock corrections."""
def source_order(message):
    if message.get('source')=='deepseek':
        seq=message.get('event_seq')
        if type(seq) is not int or not 0<=seq<20000:
            raise ValueError('Invalid DeepSeek event ordering')
        return 'deepseek-seq:'+str(seq).zfill(5)
    return message.get('timestamp','')
