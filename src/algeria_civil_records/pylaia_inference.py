"""Minimal batch-one CPU adapter for the published Belfort LaiaCRNN checkpoint.

Matches PyLaia's ConvBlock, LaiaCRNN and image_to_sequence tensor path.
No training stack or optional n-gram decoder is imported. See docs/line-pilot.md.
"""
from enum import Enum
import torch
from torch import nn


class Monitor(str,Enum):
    va_loss='va_loss';va_cer='va_cer';va_wer='va_wer'


class CallbackMetadata:
    """Inert replacement for callback class references used only as checkpoint keys."""


def load_belfort(snapshot):
    allow=[(int,'jsonargparse.typing.PositiveInt'),(int,'jsonargparse.typing.NonNegativeInt'),
           (float,'jsonargparse.typing.PositiveFloat'),(float,'jsonargparse.typing.NonNegativeFloat'),
           (float,'jsonargparse.typing.ClosedUnitInterval'),nn.LeakyReLU,nn.LSTM,
           (Monitor,'laia.common.arguments.Monitor'),
           (CallbackMetadata,'pytorch_lightning.callbacks.model_checkpoint.ModelCheckpoint'),
           (CallbackMetadata,'pytorch_lightning.callbacks.early_stopping.EarlyStopping')]
    with torch.serialization.safe_globals(allow):
        config=torch.load(snapshot/'model',map_location='cpu',weights_only=True)
        weights=torch.load(snapshot/'weights.ckpt',map_location='cpu',weights_only=True)
    if config['module']!='laia.models.htr.laia_crnn' or config['name']!='LaiaCRNN':
        raise ValueError('Unexpected PyLaia architecture')
    model=BelfortCRNN(config['kwargs']).eval()
    model.load_state_dict({k.removeprefix('model.'):v for k,v in weights['state_dict'].items()},strict=True)
    symbols={int(i):s for s,i in (line.rsplit(' ',1) for line in (snapshot/'syms.txt').read_text().splitlines())}
    if symbols[0]!='<ctc>': raise ValueError('Unexpected CTC blank index')
    return model,symbols


class Block(nn.Module):
    def __init__(self,ni,nh,kernel,stride,dilation,pool,batchnorm,activation):
        super().__init__()
        self.conv=nn.Conv2d(ni,nh,kernel,stride=stride,padding=tuple((k-1)//2*d for k,d in zip(kernel,dilation)),dilation=dilation,bias=not batchnorm)
        self.batchnorm=nn.BatchNorm2d(nh) if batchnorm else nn.Identity()
        self.activation=activation()
        self.pool=nn.MaxPool2d(pool) if pool[0]*pool[1]>=2 else nn.Identity()

    def forward(self,x):
        return self.pool(self.activation(self.batchnorm(self.conv(x))))


class BelfortCRNN(nn.Module):
    def __init__(self,c):
        super().__init__()
        if c['image_sequencer']!='none-16' or c['vertical_text'] or c.get('use_masks',False) or any(c['cnn_dropout']):
            raise ValueError('Unsupported Belfort configuration')
        layers=[];ni=c['num_input_channels']
        for i,nh in enumerate(c['cnn_num_features']):
            layers.append(Block(ni,nh,c['cnn_kernel_size'][i],c['cnn_stride'][i],c['cnn_dilation'][i],c['cnn_poolsize'][i],c['cnn_batchnorm'][i],c['cnn_activation'][i]));ni=nh
        self.conv=nn.Sequential(*layers)
        self.rnn=c['rnn_type'](ni*16,c['rnn_units'],c['rnn_layers'],dropout=c['rnn_dropout'],bidirectional=True)
        self.linear=nn.Linear(2*c['rnn_units'],c['num_output_labels'])

    def forward(self,x):
        x=self.conv(x)
        if x.shape[2]!=16: raise ValueError('Expected fixed input height 128')
        x=x.permute(3,0,1,2).contiguous().view(x.shape[3],x.shape[0],-1)
        x,_=self.rnn(x)
        return self.linear(x)


from .ctc import greedy_ctc
