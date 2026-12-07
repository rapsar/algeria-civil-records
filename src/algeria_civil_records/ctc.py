"""Pure-Python CTC decoding shared with the optional PyLaia adapter."""
def greedy_ctc(ids,symbols):
    text=[];previous=None
    for i in ids:
        if i!=previous and i!=0: text.append(symbols[i])
        previous=i
    return ''.join(text).replace('<space>',' ')
